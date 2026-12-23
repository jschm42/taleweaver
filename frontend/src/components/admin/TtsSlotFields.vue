<script setup lang="ts">
/**
 * TtsSlotFields — the speech setup of one slot (the Game Master narration or the dialogue
 * slot): provider, voice, model and the playback flags. The server-wide speech server URL
 * (`custom_openai_url`) is shared, so it is a separate model bound to the base settings.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { api } from '@/composables/useApi'
import ElevenLabsVoiceField from '@/components/common/ElevenLabsVoiceField.vue'
import OpenAICompatibleTtsFields from '@/components/common/OpenAICompatibleTtsFields.vue'
import BrowserVoiceFields from '@/components/common/BrowserVoiceFields.vue'
import UiField from '@/components/ui/UiField.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import { CONTROL_INPUT_CLASS } from '@/components/ui/fieldContext'
import {
  GOOGLE_TTS_MODELS,
  GOOGLE_TTS_VOICES,
  TTS_PROVIDER_OPTIONS,
  ttsSupportsVocalTags,
} from '@/utils/ttsCatalog'

const slot = defineModel<Record<string, any>>({ required: true })
const baseUrl = defineModel<string>('baseUrl', { required: true })

const props = withDefaults(
  defineProps<{
    configuredKeys: Record<string, any>
    idPrefix: string
    voiceCatalog?: Array<{ name: string; gender?: string; description?: string }>
    /** Which speech slot this form edits: the Game Master picks its narrator, dialogue its character voices. */
    slotName?: 'narration' | 'dialogue'
  }>(),
  { slotName: 'narration' },
)

const isDialogue = computed(() => props.slotName === 'dialogue')
// The dialogue voice only speaks characters that have no voice of their own.
const voiceLabel = computed(() => (isDialogue.value ? 'Fallback voice' : 'Narrator voice'))
const elevenVoiceHint = computed(() =>
  isDialogue.value
    ? 'Used for characters without a voice of their own (voice list automatically for the rest).'
    : 'Reads the Game Master narration.',
)

const elevenLabsModelsList = ref<Array<{ model_id: string; name: string }>>([])

const isCompatible = computed((): boolean => slot.value.provider === 'custom_openai')
// Browser speech runs in each player's browser: no key, no model, no vocal tags.
const isBrowser = computed((): boolean => slot.value.provider === 'browser')
const hasServerModel = computed((): boolean => !isCompatible.value && !isBrowser.value)

// The OpenAI-compatible and browser providers work without a key, so they never warn.
const isKeyMissing = computed(() => {
  const provider = slot.value.provider
  if (provider === 'custom_openai' || provider === 'browser') return false
  return !props.configuredKeys[provider]
})

const vocalTagsSupported = computed(() => ttsSupportsVocalTags(slot.value.provider, slot.value.selected_model || ''))

function formatVoiceLabel(voiceName: string): string {
  const entry = (props.voiceCatalog ?? []).find((voice) => voice.name === voiceName)
  if (!entry) return voiceName
  const detailParts = [entry.gender, entry.description].filter(Boolean)
  if (detailParts.length === 0) return voiceName
  return `${voiceName} (${detailParts.join(', ')})`
}

const voiceOptions = computed(() => GOOGLE_TTS_VOICES.map((voice) => ({ value: voice, label: formatVoiceLabel(voice) })))
const modelOptions = computed(() =>
  slot.value.provider === 'google'
    ? GOOGLE_TTS_MODELS
    : elevenLabsModelsList.value.map((model) => ({ value: model.model_id, label: model.name })),
)

async function fetchElevenLabsModels(): Promise<void> {
  try {
    const models = await api.getElevenLabsModels()
    if (models && models.length > 0) elevenLabsModelsList.value = models
  } catch (err) {
    console.error('Failed to fetch ElevenLabs models:', err)
  }
}

onMounted(() => {
  if (slot.value.provider === 'elevenlabs') void fetchElevenLabsModels()
})

watch(() => slot.value.provider, (newProvider) => {
  if (newProvider === 'elevenlabs') {
    void fetchElevenLabsModels()
    if (!String(slot.value.selected_model || '').startsWith('eleven_')) slot.value.selected_model = 'eleven_v4'
  } else if (newProvider === 'google' && !String(slot.value.selected_model || '').startsWith('gemini-')) {
    slot.value.selected_model = 'gemini-3.8-flash-tts'
  } else if (newProvider === 'custom_openai' && /^(gemini-|eleven_)/.test(String(slot.value.selected_model || ''))) {
    slot.value.selected_model = ''
  }
})
</script>

<template>
  <div class="space-y-5">
    <UiNotice v-if="isKeyMissing" tone="warn" title="API key missing">
      No key for {{ slot.provider === 'google' ? 'Google Gemini' : 'ElevenLabs' }}. Add one before turning on speech.
    </UiNotice>

    <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
      <UiField :id="`${props.idPrefix}-provider`" label="Provider">
        <UiSelect v-model="slot.provider" :options="TTS_PROVIDER_OPTIONS" />
      </UiField>
      <UiField v-if="slot.provider === 'google'" :id="`${props.idPrefix}-voice`" :label="voiceLabel">
        <UiSelect v-model="slot.selected_voice" :options="voiceOptions" />
      </UiField>
      <UiField
        v-if="slot.provider === 'elevenlabs'"
        :id="`${props.idPrefix}-eleven`"
        :label="voiceLabel"
        :hint="elevenVoiceHint"
      >
        <ElevenLabsVoiceField v-model="slot.elevenlabs_voice_id" :input-class="CONTROL_INPUT_CLASS" />
      </UiField>
    </div>

    <BrowserVoiceFields
      v-if="isBrowser"
      v-model:narrator="slot.browser_voice"
      v-model:characters="slot.browser_character_voices"
      :mode="isDialogue ? 'characters' : 'narrator'"
      :input-class="CONTROL_INPUT_CLASS"
    />

    <OpenAICompatibleTtsFields
      v-if="isCompatible"
      v-model:base-url="baseUrl"
      v-model:model="slot.selected_model"
      v-model:voice="slot.custom_openai_voice"
      v-model:format="slot.custom_openai_format"
      v-model:instructions="slot.custom_openai_instructions"
      :id-prefix="props.idPrefix"
      :voice-label="voiceLabel"
      :input-class="CONTROL_INPUT_CLASS"
    />

    <UiField
      v-if="hasServerModel"
      :id="`${props.idPrefix}-model`"
      :label="slot.provider === 'google' ? 'Gemini model' : 'ElevenLabs model'"
    >
      <UiSelect v-model="slot.selected_model" :options="modelOptions" class="md:max-w-sm" />
    </UiField>

    <div v-if="hasServerModel" class="space-y-4">
      <UiToggle
        v-model="slot.use_vocal_tags"
        :disabled="!vocalTagsSupported"
        label="Vocal tags"
        :description="vocalTagsSupported ? 'Emotional markers such as [shouting] or (whispering).' : 'Not supported by this model.'"
      />
      <UiToggle
        v-if="slot.provider === 'google' && String(slot.selected_model || '').startsWith('gemini-')"
        v-model="slot.use_streaming"
        label="Streaming API"
        description="Streams the audio (Server-Sent Events), so playback starts sooner. Off uses one plain request per line."
      />
    </div>
  </div>
</template>
