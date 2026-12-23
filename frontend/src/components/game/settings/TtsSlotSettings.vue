<script setup lang="ts">
/**
 * TtsSlotSettings — the speech setup of one slot (Game Master narration or dialogue) in the
 * in-game Text to Speech tab. The admin settings of Admin -> Speech are the defaults; a change
 * here is stored on the session and wins over them. Server keys and the speech server URL stay
 * admin-owned.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { api } from '@/composables/useApi'
import { isBrowserTtsSupported, loadBrowserVoices } from '@/services/browserTts'
import { TTS_SLOT_META, type TtsSlotConfig, type TtsSlotName } from '@/types/tts'
import type { TtsVoice } from '@/types'
import {
  GOOGLE_TTS_MODELS,
  GOOGLE_TTS_VOICES,
  TTS_PROVIDER_SHORT_LABELS,
  ttsSupportsVocalTags,
} from '@/utils/ttsCatalog'

const config = defineModel<TtsSlotConfig>({ required: true })

const props = defineProps<{
  slotName: TtsSlotName
  /** Providers the player may pick (configured server key or keyless). */
  providers: string[]
  /** True when this slot has its own session setup (else the admin setup applies). */
  override?: boolean
}>()

const emit = defineEmits<{ (e: 'reset'): void }>()

const CUSTOM_VOICE = '__custom__'
const FORMATS = [
  { value: 'mp3', label: 'MP3' },
  { value: 'wav', label: 'WAV' },
  { value: 'pcm', label: 'PCM' },
]
const FIELD_CLASS =
  'w-full rounded-xl border border-white/10 bg-slate-950/60 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-amber-400/60 focus:outline-none'

const meta = computed(() => TTS_SLOT_META[props.slotName])
// The configured provider always stays selectable, even when the admin key policy changed.
const providerOptions = computed(() => {
  const ids = [...new Set([...props.providers, config.value.provider].filter(Boolean))]
  return ids.map((id) => ({ value: id, label: TTS_PROVIDER_SHORT_LABELS[id] ?? id }))
})

const elevenVoices = ref<TtsVoice[]>([])
const elevenModels = ref<Array<{ model_id: string; name: string }>>([])
const browserVoices = ref<SpeechSynthesisVoice[]>([])

const isElevenListed = computed(() => elevenVoices.value.some((voice) => voice.id === config.value.elevenlabs_voice_id))
const elevenSelection = computed({
  get: () => (isElevenListed.value ? config.value.elevenlabs_voice_id : CUSTOM_VOICE),
  set: (value: string) => {
    if (value !== CUSTOM_VOICE) config.value.elevenlabs_voice_id = value
  },
})
const vocalTagsSupported = computed(() => ttsSupportsVocalTags(config.value.provider, config.value.selected_model || ''))

const browserLanguage = ref('')
const languageOf = (voice: SpeechSynthesisVoice): string => voice.lang.slice(0, 2).toLowerCase()
const browserLanguages = computed(() => [...new Set(browserVoices.value.map(languageOf))].sort())
const shownBrowserVoices = computed(() => {
  const own = browserLanguage.value || (navigator.language || 'en').slice(0, 2).toLowerCase()
  const matching = browserVoices.value.filter((voice) => languageOf(voice) === own)
  return matching.length ? matching : browserVoices.value
})
const browserNarratorOptions = computed(() => [
  { value: '', label: 'Automatic (best voice for the story language)' },
  ...shownBrowserVoices.value.map((voice) => ({ value: voice.name, label: `${voice.name} (${voice.lang})` })),
])
const browserCharacterVoices = computed({
  get: () => config.value.browser_character_voices,
  set: (names: string[]) => {
    config.value.browser_character_voices = names
  },
})

function isBrowserVoiceChosen(name: string): boolean {
  return browserCharacterVoices.value.includes(name)
}

function toggleBrowserVoice(name: string): void {
  browserCharacterVoices.value = isBrowserVoiceChosen(name)
    ? browserCharacterVoices.value.filter((entry) => entry !== name)
    : [...browserCharacterVoices.value, name]
}

async function loadProviderChoices(provider: string): Promise<void> {
  if (provider === 'elevenlabs' && !elevenVoices.value.length) {
    try {
      const [voices, models] = await Promise.all([api.getTtsVoices('elevenlabs'), api.getElevenLabsModels()])
      elevenVoices.value = voices.voices
      elevenModels.value = models
    } catch (err) {
      console.warn('Could not load ElevenLabs voices', err)
    }
  }
  if (provider === 'browser' && !browserVoices.value.length && isBrowserTtsSupported()) {
    browserVoices.value = [...(await loadBrowserVoices())].sort(
      (a, b) => a.lang.localeCompare(b.lang) || a.name.localeCompare(b.name),
    )
  }
}

onMounted(() => void loadProviderChoices(config.value.provider))
watch(() => config.value.provider, (provider) => void loadProviderChoices(provider))
</script>

<template>
  <div class="space-y-3 rounded-2xl border border-white/10 bg-slate-950/40 p-3">
    <div class="flex items-center gap-3">
      <i :class="['ra', meta.icon, 'w-5 shrink-0 text-center text-base text-amber-400/80']" aria-hidden="true"></i>
      <div class="min-w-0 flex-1">
        <p class="text-sm font-semibold leading-tight text-slate-100">{{ meta.label }}</p>
        <p class="truncate text-[11px] leading-tight text-slate-400">{{ meta.description }}</p>
      </div>
      <button
        v-if="props.override"
        type="button"
        class="shrink-0 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-[10px] font-black uppercase tracking-widest text-slate-300 transition-colors hover:text-white cursor-pointer"
        title="Use the administrator's setup for this slot again"
        @click="emit('reset')"
      >
        Admin default
      </button>
    </div>

    <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
      <label class="space-y-1">
        <span class="block px-1 text-[10px] font-black uppercase tracking-widest text-slate-500">Provider</span>
        <select v-model="config.provider" :class="FIELD_CLASS">
          <option v-for="option in providerOptions" :key="option.value" :value="option.value">{{ option.label }}</option>
        </select>
      </label>

      <template v-if="config.provider === 'google'">
        <label class="space-y-1">
          <span class="block px-1 text-[10px] font-black uppercase tracking-widest text-slate-500">Voice</span>
          <select v-model="config.selected_voice" :class="FIELD_CLASS">
            <option v-for="voice in GOOGLE_TTS_VOICES" :key="voice" :value="voice">{{ voice }}</option>
          </select>
        </label>
        <label class="space-y-1">
          <span class="block px-1 text-[10px] font-black uppercase tracking-widest text-slate-500">Model</span>
          <select v-model="config.selected_model" :class="FIELD_CLASS">
            <option v-for="model in GOOGLE_TTS_MODELS" :key="model.value" :value="model.value">{{ model.label }}</option>
          </select>
        </label>
      </template>

      <template v-else-if="config.provider === 'elevenlabs'">
        <label class="space-y-1">
          <span class="block px-1 text-[10px] font-black uppercase tracking-widest text-slate-500">Voice</span>
          <select v-model="elevenSelection" :class="FIELD_CLASS">
            <option v-for="voice in elevenVoices" :key="voice.id" :value="voice.id">{{ voice.name }}</option>
            <option :value="CUSTOM_VOICE">Other voice ID…</option>
          </select>
        </label>
        <label v-if="elevenSelection === CUSTOM_VOICE" class="space-y-1">
          <span class="block px-1 text-[10px] font-black uppercase tracking-widest text-slate-500">Voice ID</span>
          <input v-model.trim="config.elevenlabs_voice_id" :class="[FIELD_CLASS, 'font-mono']" placeholder="e.g. 21m00Tcm4TlvDq8ikWAM" />
        </label>
        <label class="space-y-1">
          <span class="block px-1 text-[10px] font-black uppercase tracking-widest text-slate-500">Model</span>
          <select v-model="config.selected_model" :class="FIELD_CLASS">
            <option v-for="model in elevenModels" :key="model.model_id" :value="model.model_id">{{ model.name }}</option>
          </select>
        </label>
      </template>

      <template v-else-if="config.provider === 'custom_openai'">
        <label class="space-y-1">
          <span class="block px-1 text-[10px] font-black uppercase tracking-widest text-slate-500">Model</span>
          <input v-model.trim="config.selected_model" :class="[FIELD_CLASS, 'font-mono']" placeholder="e.g. kokoro, tts-1" />
        </label>
        <label class="space-y-1">
          <span class="block px-1 text-[10px] font-black uppercase tracking-widest text-slate-500">Voice</span>
          <input v-model.trim="config.custom_openai_voice" :class="[FIELD_CLASS, 'font-mono']" placeholder="e.g. af_heart" />
        </label>
        <label class="space-y-1">
          <span class="block px-1 text-[10px] font-black uppercase tracking-widest text-slate-500">Format</span>
          <select v-model="config.custom_openai_format" :class="FIELD_CLASS">
            <option v-for="format in FORMATS" :key="format.value" :value="format.value">{{ format.label }}</option>
          </select>
        </label>
        <label class="space-y-1 sm:col-span-2">
          <span class="block px-1 text-[10px] font-black uppercase tracking-widest text-slate-500">Instructions</span>
          <textarea v-model="config.custom_openai_instructions" rows="2" :class="FIELD_CLASS" placeholder="Optional; sent only when filled."></textarea>
        </label>
      </template>
    </div>

    <div v-if="config.provider === 'browser'" class="space-y-2">
      <label class="space-y-1">
        <span class="block px-1 text-[10px] font-black uppercase tracking-widest text-slate-500">Narrator voice</span>
        <select v-model="config.browser_voice" :class="FIELD_CLASS">
          <option v-for="option in browserNarratorOptions" :key="option.value" :value="option.value">{{ option.label }}</option>
        </select>
      </label>
      <label v-if="browserLanguages.length > 1" class="space-y-1">
        <span class="block px-1 text-[10px] font-black uppercase tracking-widest text-slate-500">Language</span>
        <select v-model="browserLanguage" :class="FIELD_CLASS">
          <option value="">Detected</option>
          <option v-for="code in browserLanguages" :key="code" :value="code">{{ code.toUpperCase() }}</option>
        </select>
      </label>
      <p class="px-1 text-[10px] font-black uppercase tracking-widest text-slate-500">
        Character voices ({{ config.browser_character_voices.length }} chosen; none = automatic)
      </p>
      <div class="max-h-40 divide-y divide-white/5 overflow-y-auto rounded-xl border border-white/10 bg-slate-950/60">
        <label v-for="voice in shownBrowserVoices" :key="voice.name" class="flex items-center gap-2 px-3 py-1.5 text-xs text-slate-200">
          <input type="checkbox" :checked="isBrowserVoiceChosen(voice.name)" class="accent-amber-400" @change="toggleBrowserVoice(voice.name)" />
          <span class="truncate">{{ voice.name }} <span class="text-slate-500">({{ voice.lang }})</span></span>
        </label>
        <p v-if="!shownBrowserVoices.length" class="px-3 py-2 text-xs text-slate-500">This browser has no built-in voices.</p>
      </div>
    </div>

    <div v-if="config.provider === 'google' || config.provider === 'elevenlabs'" class="flex flex-wrap gap-2">
      <button
        type="button"
        role="switch"
        :aria-checked="config.use_vocal_tags"
        :disabled="!vocalTagsSupported"
        class="rounded-lg border px-2.5 py-1 text-[10px] font-black uppercase tracking-widest transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-400/60 disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer"
        :class="config.use_vocal_tags && vocalTagsSupported ? 'border-amber-400 bg-amber-500 text-slate-950' : 'border-slate-700 bg-slate-800 text-slate-400'"
        @click="config.use_vocal_tags = !config.use_vocal_tags"
      >
        Vocal tags: {{ config.use_vocal_tags && vocalTagsSupported ? 'On' : 'Off' }}
      </button>
      <button
        v-if="config.provider === 'google' && (config.selected_model || '').startsWith('gemini-')"
        type="button"
        role="switch"
        :aria-checked="config.use_streaming"
        class="rounded-lg border px-2.5 py-1 text-[10px] font-black uppercase tracking-widest transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-400/60 cursor-pointer"
        :class="config.use_streaming ? 'border-amber-400 bg-amber-500 text-slate-950' : 'border-slate-700 bg-slate-800 text-slate-400'"
        @click="config.use_streaming = !config.use_streaming"
      >
        Streaming: {{ config.use_streaming ? 'On' : 'Off' }}
      </button>
    </div>
  </div>
</template>
