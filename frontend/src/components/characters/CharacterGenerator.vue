<script setup lang="ts">
/**
 * AI help on a hero form: the author describes the character, may let the AI suggest or
 * improve that description, and generates a full sheet from it. Inside an adventure a switch
 * decides whether the adventure's setting shapes the character. The sheet goes into the
 * form's draft (reviewed and saved through the save bar); a filled profile is replaced only
 * after a confirmation.
 */
import { computed, ref, watch } from 'vue'
import { Lightbulb, Sparkles } from 'lucide-vue-next'
import type { CharacterGenerator, GeneratedCharacter } from '@/types/heroes'
import { useConfirm } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import UiButton from '@/components/ui/UiButton.vue'
import UiDisclosure from '@/components/ui/UiDisclosure.vue'
import UiField from '@/components/ui/UiField.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'
import UiToggle from '@/components/ui/UiToggle.vue'

const MAX_PROMPT = 2000

const props = defineProps<{
  generator: CharacterGenerator
  /** The form's current name; the idea and the sheet keep it. */
  name: string
  /** The form already holds a profile: ask before replacing it. */
  hasProfile: boolean
}>()

const emit = defineEmits<{
  generated: [sheet: GeneratedCharacter]
  /** True while a request runs; the form locks its fields meanwhile. */
  busy: [busy: boolean]
}>()

const confirm = useConfirm()
const toast = useToast()

const open = ref(!props.hasProfile)
const prompt = ref('')
const useSetting = ref(true)
const suggesting = ref(false)
const generating = ref(false)
const busy = computed(() => suggesting.value || generating.value)
watch(busy, (value) => emit('busy', value))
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
  if (props.hasProfile) {
    const ok = await confirm({
      title: 'Replace the profile?',
      message: 'The generated character replaces the texts, tags and stats of this form. Nothing is saved until you save.',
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
      <div class="flex flex-wrap gap-2">
        <UiButton size="sm" variant="ai" :icon="Lightbulb" :loading="suggesting" :disabled="busy" @click="suggest">{{ ideaLabel }}</UiButton>
        <UiButton size="sm" variant="ai" :icon="Sparkles" :loading="generating" :disabled="busy" @click="generate">Generate character</UiButton>
      </div>
    </div>
  </UiDisclosure>
</template>
