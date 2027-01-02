<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { settingsService } from '@/services/settingsService'
import { testService } from '@/services/testService'
import WizardTestResult from './WizardTestResult.vue'
import ElevenLabsVoiceField from '@/components/common/ElevenLabsVoiceField.vue'
import OpenAICompatibleTtsFields from '@/components/common/OpenAICompatibleTtsFields.vue'
import BrowserVoiceFields from '@/components/common/BrowserVoiceFields.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import { CONTROL_INPUT_CLASS } from '@/components/ui/fieldContext'
import WizardPage from './WizardPage.vue'
import { TTS_MODELS, needsKey, type SetupMode } from './wizardPresets'

const props = defineProps<{ mode: SetupMode }>()

const ttsForm = settingsService.ttsForm
const configuredKeys = computed(() => settingsService.configuredKeys.value)

const PROVIDERS = [
  { value: 'google', label: 'Google Gemini TTS' },
  { value: 'elevenlabs', label: 'ElevenLabs' },
  { value: 'custom_openai', label: 'OpenAI-Compatible (local or hosted)' },
  { value: 'browser', label: 'Browser Voice (free, local, for testing)' },
]

const enabled = ref(ttsForm.value.enabled)
const provider = ref(ttsForm.value.provider || 'google')
const model = ref(ttsForm.value.selected_model)
const voice = ref(ttsForm.value.selected_voice)
const elevenLabsVoiceId = ref(ttsForm.value.elevenlabs_voice_id)
const compatUrl = ref(ttsForm.value.custom_openai_url || '')
const compatVoice = ref(ttsForm.value.custom_openai_voice || '')
const compatFormat = ref(ttsForm.value.custom_openai_format || 'mp3')
const compatInstructions = ref(ttsForm.value.custom_openai_instructions || '')
const browserVoice = ref(ttsForm.value.browser_voice || '')
const browserCharacterVoices = ref<string[]>([...(ttsForm.value.browser_character_voices || [])])
const isCompatible = computed((): boolean => provider.value === 'custom_openai')
const isBrowser = computed((): boolean => provider.value === 'browser')
const errorMessage = ref('')

const models = computed(() => TTS_MODELS[provider.value] ?? [])
const modelOptions = computed(() => models.value.map((entry) => ({ value: entry.id, label: entry.name })))
const voiceOptions = computed(() => ttsForm.value.voice_catalog.map((entry) => ({
  value: entry.name,
  label: entry.description ? `${entry.name}: ${entry.description}` : entry.name,
})))
const providerNeedsKey = computed((): boolean => needsKey(provider.value, configuredKeys.value))
// The short way with OpenRouter has no page for API keys, and OpenRouter has no voices here.
const missingKeyHint = computed((): string => props.mode === 'openrouter'
  ? 'This provider needs its own API key. Choose the browser voice, or add the key later in the admin settings.'
  : 'No API key for this provider yet. Go back to the API keys page to add it.')

watch(provider, () => {
  if (isBrowser.value) return
  if (isCompatible.value) {
    if (/^(gemini-|eleven_)/.test(model.value)) model.value = ''
    return
  }
  if (!models.value.some((entry) => entry.id === model.value)) {
    model.value = models.value[0]?.id ?? ''
  }
})

async function save(): Promise<boolean> {
  errorMessage.value = ''
  if (enabled.value && provider.value === 'elevenlabs' && !elevenLabsVoiceId.value.trim()) {
    errorMessage.value = 'Choose a narrator voice, or turn narration off.'
    return false
  }
  if (enabled.value && isCompatible.value && !(compatUrl.value.trim() && model.value.trim())) {
    errorMessage.value = 'Enter the Base URL and model of the speech server, or turn narration off.'
    return false
  }
  await settingsService.saveTTSSettings({
    ...ttsForm.value,
    enabled: enabled.value,
    provider: provider.value,
    selected_model: model.value,
    selected_voice: voice.value,
    elevenlabs_voice_id: elevenLabsVoiceId.value.trim(),
    custom_openai_url: compatUrl.value.trim(),
    custom_openai_voice: compatVoice.value.trim(),
    custom_openai_format: compatFormat.value,
    custom_openai_instructions: compatInstructions.value.trim(),
    browser_voice: browserVoice.value,
    browser_character_voices: browserCharacterVoices.value,
  })
  if (settingsService.statusMessage.value?.type === 'error') {
    errorMessage.value = settingsService.statusMessage.value.text
    return false
  }
  return true
}

async function saveAndTest(): Promise<void> {
  if (await save()) {
    await testService.testTTS()
  }
}

defineExpose({ save })
</script>

<template>
  <WizardPage title="Voice narration" :error="errorMessage">
    <template #intro>
      Optional: let the Game Master read the story aloud, with a cloud provider or any OpenAI-compatible speech server (for example a local Kokoro server).
    </template>

    <UiToggle v-model="enabled" label="Read the story aloud" />

    <template v-if="enabled">
      <div class="grid gap-4 sm:grid-cols-2">
        <UiField id="wizard-tts-provider" label="Provider">
          <UiSelect v-model="provider" :options="PROVIDERS" />
        </UiField>
        <UiField v-if="!isCompatible && !isBrowser" id="wizard-tts-model" label="Model">
          <UiSelect v-model="model" :options="modelOptions" />
        </UiField>
      </div>

      <p v-if="providerNeedsKey" class="wb-hint !text-wb-warn-text">{{ missingKeyHint }}</p>

      <div v-if="isBrowser" class="space-y-3">
        <p class="wb-hint">
          Each player's browser reads the story with its own voices: free, no key, works offline. Quality depends on
          the browser (Edge has the best free voices). Good for testing; switch to a server provider later.
        </p>
        <BrowserVoiceFields
          v-model:narrator="browserVoice"
          v-model:characters="browserCharacterVoices"
          :input-class="CONTROL_INPUT_CLASS"
        />
      </div>
      <UiField v-else-if="provider === 'google'" id="wizard-tts-voice" label="Narrator voice">
        <UiSelect v-model="voice" :options="voiceOptions" />
      </UiField>
      <OpenAICompatibleTtsFields
        v-else-if="isCompatible"
        v-model:base-url="compatUrl"
        v-model:model="model"
        v-model:voice="compatVoice"
        v-model:format="compatFormat"
        v-model:instructions="compatInstructions"
        id-prefix="wizard-tts-compat"
        :input-class="CONTROL_INPUT_CLASS"
        :show-advanced="false"
      />
      <UiField v-else id="wizard-tts-eleven" label="Narrator voice">
        <ElevenLabsVoiceField v-model="elevenLabsVoiceId" input-id="wizard-tts-eleven" :input-class="CONTROL_INPUT_CLASS" />
      </UiField>

      <div class="flex flex-wrap items-center gap-3">
        <UiButton class="max-sm:min-h-10" :disabled="providerNeedsKey" @click="saveAndTest">Save and play sample</UiButton>
        <WizardTestResult test-key="tts" />
      </div>
    </template>
  </WizardPage>
</template>
