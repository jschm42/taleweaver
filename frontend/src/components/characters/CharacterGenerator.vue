<script setup lang="ts">
/**
 * AI help on a character form, a block that opens and closes (open for a new, empty character):
 * the author describes the character, may let the
 * AI suggest or improve that description, and generates the sheet from it, or only the picked
 * parts (profile, stats, starting items, combat; the generator says which it offers). Inside an
 * adventure a switch decides whether the adventure's setting shapes the character. The result
 * goes into the form's draft (reviewed and saved through the save bar); filled parts are
 * replaced only after a confirmation.
 */
import { computed, ref, watch } from 'vue'
import { Lightbulb, Sparkles } from 'lucide-vue-next'
import type { CharacterGenerator, GeneratedCharacter, GenerationPart } from '@/types/heroes'
import { useConfirm } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import UiButton from '@/components/ui/UiButton.vue'
import UiCheckbox from '@/components/ui/UiCheckbox.vue'
import UiDisclosure from '@/components/ui/UiDisclosure.vue'
import UiField from '@/components/ui/UiField.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'
import UiToggle from '@/components/ui/UiToggle.vue'

const MAX_PROMPT = 2000

/** Shared with the form: its single-field AI buttons use them too. */
const prompt = defineModel<string>('prompt', { required: true })
const useSetting = defineModel<boolean>('useSetting', { required: true })

const props = defineProps<{
  generator: CharacterGenerator
  /** The form's current name; the idea and the sheet keep it. */
  name: string
  /** The form already holds a profile: ask before replacing it. */
  hasProfile: boolean
  /** The form's current sheet; generating some parts builds on the others. */
  sheet?: Record<string, unknown>
  /** Another AI request of the form is running. */
  locked?: boolean
}>()

const emit = defineEmits<{
  generated: [sheet: GeneratedCharacter]
  /** True while a request runs; the form locks its fields meanwhile. */
  busy: [busy: boolean]
}>()

const confirm = useConfirm()
const toast = useToast()

const open = ref(!props.hasProfile)
const suggesting = ref(false)
const generating = ref(false)
const working = computed(() => suggesting.value || generating.value)
const busy = computed(() => working.value || props.locked)
watch(working, (value) => emit('busy', value))
const PART_LABELS: Record<GenerationPart, string> = {
  profile: 'Profile',
  stats: 'Stats',
  items: 'Equipment & inventory',
  combat: 'Combat',
}
const offered = computed<GenerationPart[]>(() => props.generator.parts ?? [])
const picked = ref<Record<GenerationPart, boolean>>({ profile: true, stats: true, items: false, combat: false })
const chosenParts = computed(() => offered.value.filter((part) => picked.value[part]))
const ideaLabel = computed(() => (prompt.value.trim() ? 'Improve description' : 'Suggest an idea'))

function errorText(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback
}

async function suggest(): Promise<void> {
  suggesting.value = true
  try {
    prompt.value = await props.generator.suggest({
      prompt: prompt.value,
      name: props.name,
      use_setting: useSetting.value,
    })
  } catch (error: unknown) {
    toast.error(errorText(error, 'Failed to write a character idea.'))
  } finally {
    suggesting.value = false
  }
}

async function generate(): Promise<void> {
  if (offered.value.length && !chosenParts.value.length) {
    toast.warn('Pick at least one part to generate.')
    return
  }
  if (props.hasProfile) {
    const what = offered.value.length ? chosenParts.value.map((part) => PART_LABELS[part].toLowerCase()).join(', ') : 'texts, tags and stats'
    const ok = await confirm({
      title: 'Replace these parts?',
      message: `The generated ${what} replace what this form holds. Nothing is saved until you save.`,
      confirmLabel: 'Replace',
    })
    if (!ok) return
  }
  generating.value = true
  try {
    const sheet = await props.generator.generate({
      prompt: prompt.value,
      name: props.name,
      use_setting: useSetting.value,
      ...(offered.value.length ? { parts: chosenParts.value, sheet: props.sheet } : {}),
    })
    emit('generated', sheet)
    toast.success('Character generated. Review it and save.')
  } catch (error: unknown) {
    toast.error(errorText(error, 'Failed to generate the character.'))
  } finally {
    generating.value = false
  }
}
</script>

<template>
  <UiDisclosure v-model:open="open" label="Generate with AI" hint="Describe the character, the AI fills in the form">
    <div class="space-y-3 rounded-xl border border-wb-line bg-wb-sunken p-4">
      <UiField
        label="Character description"
        hint="Who they are, origin, strengths, flaws. Leave empty for a surprise."
        :count="prompt.length"
        :max-length="MAX_PROMPT"
      >
        <UiTextarea v-model="prompt" :disabled="busy" :rows="3" auto-grow :maxlength="MAX_PROMPT" placeholder="e.g. A retired smuggler with a wooden leg who still owes the harbor guild money" />
      </UiField>
      <UiToggle
        v-if="props.generator.withSetting"
        v-model="useSetting"
        :disabled="busy"
        label="Use the adventure's setting"
        description="The adventure's world, tone and plot shape the character."
      />
      <fieldset v-if="offered.length" class="m-0 border-0 p-0">
        <legend class="wb-label mb-2">Generate</legend>
        <div class="flex flex-wrap gap-x-5 gap-y-2">
          <UiCheckbox v-for="part in offered" :key="part" v-model="picked[part]" :label="PART_LABELS[part]" :disabled="busy" />
        </div>
      </fieldset>
      <div class="flex flex-wrap gap-2">
        <UiButton size="sm" variant="ai" :icon="Lightbulb" :loading="suggesting" :disabled="busy" @click="suggest">{{ ideaLabel }}</UiButton>
        <UiButton size="sm" variant="ai" :icon="Sparkles" :loading="generating" :disabled="busy" @click="generate">{{ offered.length ? 'Generate' : 'Generate character' }}</UiButton>
      </div>
    </div>
  </UiDisclosure>
</template>
