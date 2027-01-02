import { ref, watch } from 'vue'
import { api } from '@/composables/useApi'
import { authState } from '@/store/auth'
import { configState } from '@/store/config'
import { audioService } from '@/services/audioService'
import { isBrowserTtsSupported, speakWithBrowser } from '@/services/browserTts'
import { extractWordAndSentenceFromEvent, resolveLocaleHint } from '@/utils/wordAtPoint'

export type WordLookupResult = {
  word: string
  meaning: string
  base_form: string
  part_of_speech: string
  target_language: string
}

export type ActiveWordCard = {
  word: string
  sentence: string
  bubbleKey: string
  bubbleText: string
  rect: { left: number; top: number; right: number; bottom: number; width: number; height: number }
  loading: boolean
  error: string | null
  result: WordLookupResult | null
}

export type BubbleTranslationState = {
  text: string
  language: string
  visible: boolean
}

const READING_HELP_KEY = 'tw_reading_help'
const MY_LANGUAGE_KEY = 'tw_my_language'

function readStoredFlag(key: string): boolean {
  try {
    return localStorage.getItem(key) === 'true'
  } catch {
    return false
  }
}

function readStoredString(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

function writeStoredString(key: string, value: string): void {
  try {
    localStorage.setItem(key, value)
  } catch {
    /* private mode */
  }
}

const currentGameId = ref('')
const readingHelpEnabled = ref(false)
const myLanguage = ref('English')
const activeCard = ref<ActiveWordCard | null>(null)
const bubbleTranslations = ref<Record<string, BubbleTranslationState>>({})
const translatingBubbles = ref<Record<string, boolean>>({})

const wordCache = new Map<string, WordLookupResult>()
const bubbleCache = new Map<string, string>()

let requestSeq = 0

function resolveProfileLanguage(): string {
  return String(authState.user?.default_language || '').trim() || 'English'
}

watch(readingHelpEnabled, (enabled) => {
  if (currentGameId.value) {
    writeStoredString(`${READING_HELP_KEY}:${currentGameId.value}`, enabled ? 'true' : 'false')
  }
  if (!enabled) {
    activeCard.value = null
  }
})

watch(myLanguage, (lang) => {
  if (currentGameId.value && lang) {
    writeStoredString(`${MY_LANGUAGE_KEY}:${currentGameId.value}`, lang)
  }
  activeCard.value = null
})

watch(
  () => authState.user?.default_language,
  (profileLang) => {
    if (!currentGameId.value || !profileLang) return
    if (readStoredString(`${MY_LANGUAGE_KEY}:${currentGameId.value}`) === null) {
      myLanguage.value = profileLang
    }
  },
)

export function useReadingHelp() {
  function initSession(gameId: string): void {
    currentGameId.value = gameId
    readingHelpEnabled.value = readStoredFlag(`${READING_HELP_KEY}:${gameId}`)
    const storedMyLang = readStoredString(`${MY_LANGUAGE_KEY}:${gameId}`)
    myLanguage.value = storedMyLang !== null && storedMyLang.trim() ? storedMyLang : resolveProfileLanguage()
    activeCard.value = null
    bubbleTranslations.value = {}
    translatingBubbles.value = {}
  }

  function closeCard(): void {
    activeCard.value = null
  }

  async function lookupWord(params: {
    word: string
    sentence: string
    bubbleKey: string
    bubbleText: string
    rect: DOMRect
  }): Promise<void> {
    const gameId = currentGameId.value
    const targetLanguage = myLanguage.value.trim() || resolveProfileLanguage()
    if (!gameId || !params.word.trim()) return

    const rectSnap = {
      left: params.rect.left,
      top: params.rect.top,
      right: params.rect.right,
      bottom: params.rect.bottom,
      width: params.rect.width,
      height: params.rect.height,
    }

    const cacheKey = `${targetLanguage}::${params.sentence}::${params.word}`
    const cached = wordCache.get(cacheKey)
    if (cached) {
      activeCard.value = {
        word: params.word,
        sentence: params.sentence,
        bubbleKey: params.bubbleKey,
        bubbleText: params.bubbleText,
        rect: rectSnap,
        loading: false,
        error: null,
        result: cached,
      }
      return
    }

    const seq = ++requestSeq
    activeCard.value = {
      word: params.word,
      sentence: params.sentence,
      bubbleKey: params.bubbleKey,
      bubbleText: params.bubbleText,
      rect: rectSnap,
      loading: true,
      error: null,
      result: null,
    }

    try {
      const result = await api.lookupWord(gameId, {
        word: params.word,
        sentence: params.sentence,
        target_language: targetLanguage,
      })
      wordCache.set(cacheKey, result)
      if (seq === requestSeq && activeCard.value) {
        activeCard.value = { ...activeCard.value, loading: false, result }
      }
    } catch (err: any) {
      if (seq === requestSeq && activeCard.value) {
        activeCard.value = {
          ...activeCard.value,
          loading: false,
          error: err?.message || 'Word lookup failed.',
        }
      }
    }
  }

  async function translateBubble(bubbleKey: string, text: string): Promise<void> {
    const gameId = currentGameId.value
    const targetLanguage = myLanguage.value.trim() || resolveProfileLanguage()
    const cleanText = String(text || '').trim()
    if (!gameId || !cleanText) return

    const existing = bubbleTranslations.value[bubbleKey]
    if (existing && existing.language === targetLanguage) {
      bubbleTranslations.value = {
        ...bubbleTranslations.value,
        [bubbleKey]: { ...existing, visible: !existing.visible },
      }
      return
    }

    const cacheKey = `${targetLanguage}::${cleanText}`
    const cached = bubbleCache.get(cacheKey)
    if (cached) {
      bubbleTranslations.value = {
        ...bubbleTranslations.value,
        [bubbleKey]: { text: cached, language: targetLanguage, visible: true },
      }
      return
    }

    translatingBubbles.value = { ...translatingBubbles.value, [bubbleKey]: true }
    try {
      const res = await api.translateSessionText(gameId, {
        text: cleanText,
        language: targetLanguage,
      })
      const translated = String(res.translated_text || '').trim() || cleanText
      bubbleCache.set(cacheKey, translated)
      bubbleTranslations.value = {
        ...bubbleTranslations.value,
        [bubbleKey]: { text: translated, language: res.language || targetLanguage, visible: true },
      }
    } finally {
      translatingBubbles.value = { ...translatingBubbles.value, [bubbleKey]: false }
    }
  }

  function hideBubbleTranslation(bubbleKey: string): void {
    const existing = bubbleTranslations.value[bubbleKey]
    if (!existing) return
    bubbleTranslations.value = {
      ...bubbleTranslations.value,
      [bubbleKey]: { ...existing, visible: false },
    }
  }

  function getBubbleTranslation(bubbleKey: string): BubbleTranslationState | null {
    if (!readingHelpEnabled.value) return null
    const entry = bubbleTranslations.value[bubbleKey]
    if (!entry || !entry.visible) return null
    if (entry.language !== (myLanguage.value.trim() || resolveProfileLanguage())) return null
    return entry
  }

  function isTranslatingBubble(bubbleKey: string): boolean {
    return Boolean(translatingBubbles.value[bubbleKey])
  }

  function handleBubbleTap(
    event: MouseEvent,
    bubbleKey: string,
    bubbleText: string,
    storyLanguage?: string | null,
  ): boolean {
    if (!readingHelpEnabled.value) return false
    const container = event.currentTarget as HTMLElement | null
    if (!container) return false
    const extracted = extractWordAndSentenceFromEvent(
      event,
      container,
      resolveLocaleHint(storyLanguage),
    )
    if (!extracted) return false
    void lookupWord({
      word: extracted.word,
      sentence: extracted.sentence,
      bubbleKey,
      bubbleText,
      rect: extracted.rect,
    })
    return true
  }

  function speakWord(word: string, storyLanguage?: string | null): void {
    const clean = String(word || '').trim()
    if (!clean) return
    const bcp47 = resolveLocaleHint(storyLanguage)
    if (configState.isTtsEnabled) {
      audioService.unlock()
      void audioService.speak(clean)
      return
    }
    if (isBrowserTtsSupported()) {
      void speakWithBrowser(clean, { language: bcp47 })
    }
  }

  return {
    currentGameId,
    readingHelpEnabled,
    myLanguage,
    activeCard,
    initSession,
    closeCard,
    lookupWord,
    translateBubble,
    hideBubbleTranslation,
    getBubbleTranslation,
    isTranslatingBubble,
    handleBubbleTap,
    speakWord,
  }
}
