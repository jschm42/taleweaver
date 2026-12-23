<script setup lang="ts">
/**
 * BrowserVoiceFields — choose the voices of the "Browser Voice" TTS provider.
 *
 * One list of the voices this browser has. Each row has two columns: "Narrator" (exactly one
 * voice reads everything the Game Master says; "Automatic" picks the best voice of the story
 * language) and "Character" (any number of voices NPCs and the protagonist may use, each
 * character keeps one). Stored by name in the TTS settings (`browser_voice`,
 * `browser_character_voices`). Players' browsers use the chosen voices they have; otherwise
 * they pick voices for the story's language themselves.
 */
import { computed, onMounted, onUnmounted, ref, useId } from 'vue'
import { Volume2 } from 'lucide-vue-next'
import { isBrowserTtsSupported, loadBrowserVoices, previewBrowserVoice } from '@/services/browserTts'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSelect from '@/components/ui/UiSelect.vue'

const narrator = defineModel<string>('narrator', { default: '' })
const characters = defineModel<string[]>('characters', { default: () => [] })

/** Kept for callers that still pass it; the fields use the Workbench components. */
defineProps<{
  inputClass?: string
}>()

const ALL_LANGUAGES = ''
const PREVIEW_TEXT = 'The old door creaks open. "Who goes there?" a voice whispers from the dark.'
/** Radio group per field, so several slots on one page do not share the narrator choice. */
const narratorGroup = `browser-narrator-${useId()}`

const supported = isBrowserTtsSupported()
const voices = ref<SpeechSynthesisVoice[]>([])
const language = ref(ALL_LANGUAGES)
const previewing = ref<string | null>(null)

function languageOf(voice: SpeechSynthesisVoice): string {
  return (voice.lang || '??').slice(0, 2).toLowerCase()
}

async function refreshVoices(): Promise<void> {
  voices.value = [...(await loadBrowserVoices())].sort(
    (a, b) => a.lang.localeCompare(b.lang) || a.name.localeCompare(b.name),
  )
  if (language.value) return
  const own = navigator.language.slice(0, 2).toLowerCase()
  if (voices.value.some((voice) => languageOf(voice) === own)) language.value = own
}

onMounted(() => {
  if (!supported) return
  void refreshVoices()
  window.speechSynthesis.addEventListener('voiceschanged', refreshVoices)
})
onUnmounted(() => {
  if (supported) window.speechSynthesis.removeEventListener('voiceschanged', refreshVoices)
})

const languages = computed(() => [...new Set(voices.value.map(languageOf))].sort())
const shownVoices = computed(() =>
  language.value ? voices.value.filter((voice) => languageOf(voice) === language.value) : voices.value,
)
const languageOptions = computed(() => [
  { value: ALL_LANGUAGES, label: `All languages (${voices.value.length} voices)` },
  ...languages.value.map((code) => ({ value: code, label: code.toUpperCase() })),
])
/** Chosen names this browser does not have (still saved; other browsers may have them). */
const missingNames = computed(() => {
  const known = new Set(voices.value.map((voice) => voice.name))
  return [narrator.value, ...characters.value].filter((name) => name && !known.has(name))
})
const hasChoice = computed(() => Boolean(narrator.value || characters.value.length))
const summary = computed(
  () =>
    `Narrator: ${narrator.value || 'automatic'} · Character voices: ${
      characters.value.length ? `${characters.value.length} chosen` : 'automatic'
    }`,
)

function isCharacterVoice(name: string): boolean {
  return characters.value.includes(name)
}

function toggleCharacterVoice(name: string): void {
  characters.value = isCharacterVoice(name)
    ? characters.value.filter((entry) => entry !== name)
    : [...characters.value, name]
}

function resetVoices(): void {
  narrator.value = ''
  characters.value = []
}

async function preview(name: string): Promise<void> {
  previewing.value = name
  try {
    await previewBrowserVoice(name, PREVIEW_TEXT)
  } finally {
    if (previewing.value === name) previewing.value = null
  }
}
</script>

<template>
  <div class="space-y-4">
    <UiNotice v-if="!supported" tone="warn">
      This browser has no built-in speech. Open the settings in Edge, Chrome or Firefox to choose voices.
    </UiNotice>
    <template v-else>
      <div class="flex flex-wrap items-end justify-between gap-3">
        <UiField
          id="browser-voice-language"
          label="Language filter"
          hint="Picks are kept when you change the language."
          class="w-full sm:max-w-xs"
        >
          <UiSelect v-model="language" :options="languageOptions" />
        </UiField>
        <UiButton v-if="hasChoice" variant="ghost" size="sm" @click="resetVoices">Use automatic voices</UiButton>
      </div>

      <div class="space-y-2">
        <p class="wb-hint">{{ summary }}</p>
        <div class="overflow-hidden rounded-xl border border-wb-line-strong bg-wb-raised">
          <div
            class="grid grid-cols-[minmax(0,1fr)_5.5rem_5.5rem_1.75rem] items-center gap-2 border-b border-wb-line px-3 py-2"
          >
            <span class="wb-overline">Voice</span>
            <span class="wb-overline text-center">Narrator</span>
            <span class="wb-overline text-center">Character</span>
            <span aria-hidden="true"></span>
          </div>

          <div
            class="grid grid-cols-[minmax(0,1fr)_5.5rem_5.5rem_1.75rem] items-center gap-2 border-b border-wb-line px-3 py-2"
            :class="narrator === '' ? 'bg-wb-accent-soft' : ''"
          >
            <div class="min-w-0">
              <p class="wb-label !text-wb-strong">Automatic</p>
              <p class="wb-hint">Best voice for the story language</p>
            </div>
            <span class="flex justify-center">
              <input
                type="radio"
                :name="narratorGroup"
                class="h-4 w-4 cursor-pointer accent-wb-accent"
                :checked="narrator === ''"
                aria-label="Automatic narrator voice"
                @change="narrator = ''"
              />
            </span>
            <span aria-hidden="true"></span>
            <span aria-hidden="true"></span>
          </div>

          <div
            v-for="voice in shownVoices"
            :key="voice.name"
            class="grid grid-cols-[minmax(0,1fr)_5.5rem_5.5rem_1.75rem] items-center gap-2 border-b border-wb-line px-3 py-2 last:border-b-0"
            :class="narrator === voice.name ? 'bg-wb-accent-soft' : ''"
          >
            <div class="min-w-0">
              <p class="wb-label !text-wb-strong truncate" :title="voice.name">{{ voice.name }}</p>
              <p class="wb-hint">{{ voice.lang }}{{ voice.localService ? '' : ' · online' }}</p>
            </div>
            <span class="flex justify-center">
              <input
                type="radio"
                :name="narratorGroup"
                class="h-4 w-4 cursor-pointer accent-wb-accent"
                :checked="narrator === voice.name"
                :aria-label="`Use ${voice.name} as the narrator voice`"
                @change="narrator = voice.name"
              />
            </span>
            <span class="flex justify-center">
              <input
                type="checkbox"
                class="h-4 w-4 cursor-pointer accent-wb-accent"
                :checked="isCharacterVoice(voice.name)"
                :aria-label="`Let characters use ${voice.name}`"
                @change="toggleCharacterVoice(voice.name)"
              />
            </span>
            <UiIconButton
              :icon="Volume2"
              :label="`Play a sample with ${voice.name}`"
              size="sm"
              :class="{ '!text-wb-accent-text': previewing === voice.name }"
              @click="preview(voice.name)"
            />
          </div>
          <p v-if="shownVoices.length === 0" class="wb-hint p-3">No voices for this language.</p>
        </div>
      </div>

      <p class="wb-hint">
        <strong class="text-wb-strong">Narrator</strong> reads everything the Game Master says (one voice).
        <strong class="text-wb-strong">Character</strong> marks the voices NPCs and the protagonist may use (any
        number; each character keeps one). Players hear only the voices their own browser has; otherwise their browser
        picks voices for the story language. "Online" voices need an internet connection.
      </p>
      <p v-if="missingNames.length" class="wb-hint !text-wb-warn-text">
        Not available in this browser: {{ missingNames.join(', ') }}
      </p>
    </template>
  </div>
</template>
