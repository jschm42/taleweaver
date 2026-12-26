/**
 * The AI buttons next to the single fields of a character form. An empty field is written, a
 * filled one is replaced by a better version after a confirmation; the result goes into the
 * form's draft, so it is reviewed and saved with the save bar.
 */
import { computed, ref, type ComputedRef } from 'vue'
import type { CharacterGenerator, GeneratedCharacter, GeneratedField, HeroPreset } from '@/types/heroes'
import { useConfirm } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'

const FIELD_LABELS: Record<GeneratedField, string> = {
  name: 'name',
  role: 'role',
  teaser: 'teaser',
  description: 'description',
  goal: 'goal',
  character: 'personality',
  appearance: 'appearance',
  tags: 'tags',
}

export interface CharacterFieldSource {
  generator: () => CharacterGenerator | undefined
  sheet: () => HeroPreset
  /** The author's description in the "Generate with AI" panel. */
  prompt: () => string
  useSetting: () => boolean
  apply: (sheet: GeneratedCharacter) => void
}

export interface CharacterFieldGenerator {
  busy: ComputedRef<boolean>
  button: (field: GeneratedField) => { label: string; loading: boolean }
  generate: (field: GeneratedField) => Promise<void>
}

export function useCharacterFieldGenerator(source: CharacterFieldSource): CharacterFieldGenerator {
  const confirm = useConfirm()
  const toast = useToast()
  const running = ref<GeneratedField | null>(null)

  const isFilled = (field: GeneratedField): boolean => source.sheet()[field].length > 0

  function button(field: GeneratedField): { label: string; loading: boolean } {
    const verb = isFilled(field) ? 'Rewrite' : 'Write'
    return { label: `${verb} the ${FIELD_LABELS[field]} with AI`, loading: running.value === field }
  }

  async function mayReplace(field: GeneratedField): Promise<boolean> {
    if (!isFilled(field)) return true
    return confirm({
      title: `Rewrite the ${FIELD_LABELS[field]}?`,
      message: 'The AI version replaces what this field holds. Nothing is saved until you save.',
      confirmLabel: 'Rewrite',
    })
  }

  async function generate(field: GeneratedField): Promise<void> {
    const generator = source.generator()
    if (!generator || running.value || !(await mayReplace(field))) return
    const sheet = source.sheet()
    running.value = field
    try {
      const result = await generator.generateField({
        field,
        prompt: source.prompt(),
        use_setting: source.useSetting(),
        sheet: { ...sheet },
      })
      // The author may have opened another character meanwhile.
      if (source.sheet().id === sheet.id) source.apply(result)
    } catch (error: unknown) {
      const message = error instanceof Error ? error.message : ''
      toast.error(message || `Failed to write the ${FIELD_LABELS[field]}.`)
    } finally {
      running.value = null
    }
  }

  return { busy: computed(() => running.value !== null), button, generate }
}
