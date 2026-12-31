<script setup lang="ts">
import { ArrowRight, Volume2 } from 'lucide-vue-next'
import { computed } from 'vue'
import { cloneValue, useDraft } from '@/composables/useDraft'
import TtsSlotFields from './TtsSlotFields.vue'
import ElevenLabsVoiceSettingsCard from './ElevenLabsVoiceSettingsCard.vue'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiField from '@/components/ui/UiField.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import TestResultNote from './TestResultNote.vue'
import { elevenLabsModels } from '@/utils/elevenLabsVoiceSettings'

const props = defineProps<{
  ttsForm: any
  configuredKeys: any
  isSubmitting: boolean
  testResults: any
}>()

const emit = defineEmits<{
  (e: 'save', payload: any): void
  (e: 'test', payload: any, slot: 'narration' | 'dialogue'): void
  (e: 'switchSection', section: string): void
}>()

const { draft: localForm, isDirty, changedCount, reset } = useDraft(() => props.ttsForm)
const activeElevenLabsModels = computed(() => elevenLabsModels(localForm.value))
</script>

<template>
  <div class="space-y-6">
    <PageHeader
      title="Text-to-speech"
      description="The Game Master reads narration; spoken character lines may use their own setup. Google Gemini, ElevenLabs, an OpenAI-compatible speech server (local or hosted) or the free browser voice."
    >
      <template #actions>
        <UiButton
          v-if="localForm.enabled"
          :icon="Volume2"
          :loading="testResults['tts']?.status === 'loading'"
          title="Saves the settings, then plays a test sentence in the Game Master voice"
          @click="emit('test', cloneValue(localForm), 'narration')"
        >
          Test speech
        </UiButton>
      </template>
    </PageHeader>

    <TestResultNote :result="testResults['tts']" />

    <UiCard>
      <UiToggle v-model="localForm.enabled" label="Enable text-to-speech" description="Read the narration and dialogue aloud during play." />
    </UiCard>

    <template v-if="localForm.enabled">
      <UiCard title="Game Master (narration)" description="Scene descriptions, readables and system notes.">
        <TtsSlotFields
          v-model="localForm"
          v-model:base-url="localForm.custom_openai_url"
          :configured-keys="configuredKeys"
          :voice-catalog="localForm.voice_catalog"
          slot-name="narration"
          id-prefix="admin-tts-narration"
        />
      </UiCard>

      <UiCard title="Dialogue" description="Spoken lines of the protagonist and NPCs.">
        <div class="space-y-5">
          <UiNotice title="Tip: save speech tokens with two models">
            Use a cheaper model for the Game Master and a better one for dialogue. Dialogue lines carry emotion tags
            such as [whispers], which usually only the better models perform well. Game Master narration is more even in
            tone, so a simple voice is enough.
          </UiNotice>
          <UiToggle
            v-model="localForm.use_separate_dialogue"
            label="Separate setup for dialogue"
            description="On: dialogue lines use their own provider and voice. Off: they are spoken with the Game Master setup."
          />
          <template v-if="localForm.use_separate_dialogue && localForm.dialogue">
            <TtsSlotFields
              v-model="localForm.dialogue"
              v-model:base-url="localForm.custom_openai_url"
              :configured-keys="configuredKeys"
              :voice-catalog="localForm.voice_catalog"
              slot-name="dialogue"
              id-prefix="admin-tts-dialogue"
            />
            <div class="flex flex-wrap items-center gap-3">
              <UiButton
                :icon="Volume2"
                size="sm"
                :loading="testResults['tts']?.status === 'loading'"
                title="Saves the settings, then plays a test sentence in the dialogue setup"
                @click="emit('test', cloneValue(localForm), 'dialogue')"
              >
                Test dialogue speech
              </UiButton>
              <span class="wb-hint">Characters use their voices from the voice list; the speech server URL is shared.</span>
            </div>
          </template>
        </div>
      </UiCard>

      <ElevenLabsVoiceSettingsCard
        v-if="activeElevenLabsModels.length > 0 && localForm.elevenlabs_voice_settings"
        v-model="localForm.elevenlabs_voice_settings"
        :models="activeElevenLabsModels"
      />

      <UiCard title="Playback">
        <div class="space-y-5">
          <UiToggle
            v-model="localForm.auto_speak"
            label="Start speech automatically"
            description="Games start with speech on; players can still turn it off. Off: players turn it on themselves."
          />
          <UiField label="Playback speed" :hint="`${localForm.speech_rate?.toFixed(2)}× (0.5–2.0)`">
            <input
              v-model.number="localForm.speech_rate"
              type="range"
              min="0.5"
              max="2.0"
              step="0.05"
              class="h-2 w-full cursor-pointer accent-wb-accent md:max-w-sm"
            />
          </UiField>
        </div>
      </UiCard>

      <UiCard title="Character voices">
        <template #actions>
          <UiButton size="sm" :icon-right="ArrowRight" @click="emit('switchSection', 'voice-map')">Character voices</UiButton>
        </template>
        <p class="wb-body text-wb-muted">
          NPCs and the protagonist get a voice from the voice list. ElevenLabs speaks it directly; for Google TTS and
          OpenAI-compatible servers, assign matching voices on the Character voices page. Unassigned voices use the narrator voice.
        </p>
      </UiCard>
    </template>

    <UiSaveBar
      :dirty="isDirty"
      :count="changedCount"
      :saving="isSubmitting"
      @save="emit('save', cloneValue(localForm))"
      @discard="reset"
    />
  </div>
</template>
