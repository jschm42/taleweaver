<script setup lang="ts">
/**
 * ReadingHelpCard — Floating dictionary card for a tapped word when Reading help is enabled.
 *
 * Shows the word's meaning in its sentence, base form, part of speech, a Read-aloud button,
 * and an action to translate the whole bubble below the original.
 * Positioned near the tapped word on desktop/tablet and as a bottom card on phones.
 */
import { computed, onBeforeUnmount, onMounted } from 'vue'
import { Languages, Loader2, Volume2, X } from 'lucide-vue-next'
import { useReadingHelp } from '@/composables/useReadingHelp'
import { useGameSocket } from '@/composables/useGameSocket'
import { usePhoneLayout } from '@/composables/useViewport'
import { configState } from '@/store/config'
import { isBrowserTtsSupported } from '@/services/browserTts'

const {
  activeCard,
  closeCard,
  translateBubble,
  getBubbleTranslation,
  isTranslatingBubble,
  speakWord,
  myLanguage,
} = useReadingHelp()
const { language: storyLanguage } = useGameSocket()
const isPhone = usePhoneLayout()

const canSpeak = computed(() => configState.isTtsEnabled || isBrowserTtsSupported())
const isBubbleTranslated = computed(() =>
  activeCard.value ? Boolean(getBubbleTranslation(activeCard.value.bubbleKey)) : false,
)
const isTranslating = computed(() =>
  activeCard.value ? isTranslatingBubble(activeCard.value.bubbleKey) : false,
)

const cardStyle = computed(() => {
  const card = activeCard.value
  if (!card || isPhone.value || typeof window === 'undefined') return {}

  const cardWidth = Math.min(340, window.innerWidth - 24)
  const cardHeight = 230
  const margin = 12

  let left = card.rect.left + card.rect.width / 2 - cardWidth / 2
  left = Math.max(margin, Math.min(left, window.innerWidth - cardWidth - margin))

  const spaceBelow = window.innerHeight - card.rect.bottom - margin
  const top =
    spaceBelow >= cardHeight
      ? card.rect.bottom + 8
      : Math.max(margin, card.rect.top - cardHeight - 8)

  return {
    left: `${Math.round(left)}px`,
    top: `${Math.round(top)}px`,
    width: `${Math.round(cardWidth)}px`,
  }
})

function handleTranslateBubble(): void {
  const card = activeCard.value
  if (!card) return
  void translateBubble(card.bubbleKey, card.bubbleText)
}

function handleKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && activeCard.value) {
    closeCard()
  }
}

onMounted(() => window.addEventListener('keydown', handleKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', handleKeydown))
</script>

<template>
  <Teleport to="body">
    <div
      v-if="activeCard"
      role="dialog"
      aria-label="Word lookup"
      class="fixed z-50 rounded-2xl border border-amber-400/30 bg-slate-950/95 p-4 text-slate-100 shadow-2xl backdrop-blur-md"
      :class="
        isPhone
          ? 'inset-x-3 bottom-[max(0.75rem,env(safe-area-inset-bottom))]'
          : ''
      "
      :style="cardStyle"
      @click.stop
    >
        <div class="flex items-center justify-between gap-2">
          <div class="flex min-w-0 items-center gap-2">
            <span class="truncate text-base font-black tracking-wide text-amber-300">
              {{ activeCard.word }}
            </span>
            <span
              v-if="activeCard.result?.part_of_speech"
              class="shrink-0 rounded-full border border-white/15 bg-white/5 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-slate-300"
            >
              {{ activeCard.result.part_of_speech }}
            </span>
          </div>

          <div class="flex shrink-0 items-center gap-1">
            <button
              v-if="canSpeak"
              type="button"
              class="flex h-10 w-10 items-center justify-center rounded-xl border border-white/10 bg-white/5 text-amber-300 transition-colors hover:bg-white/10 cursor-pointer"
              title="Read word aloud"
              aria-label="Read word aloud"
              @click="speakWord(activeCard.word, storyLanguage)"
            >
              <Volume2 class="h-4 w-4" />
            </button>
            <button
              type="button"
              class="flex h-10 w-10 items-center justify-center rounded-xl text-slate-400 transition-colors hover:bg-white/10 hover:text-white cursor-pointer"
              title="Close"
              aria-label="Close word lookup"
              @click="closeCard"
            >
              <X class="h-4 w-4" />
            </button>
          </div>
        </div>

        <div class="mt-2.5 min-h-[3.25rem]">
          <div v-if="activeCard.loading" class="flex items-center gap-2 text-xs text-slate-400">
            <Loader2 class="h-4 w-4 animate-spin text-amber-400" />
            <span>Looking up in {{ myLanguage }}…</span>
          </div>

          <p v-else-if="activeCard.error" class="text-xs text-red-400">
            {{ activeCard.error }}
          </p>

          <div v-else-if="activeCard.result" class="space-y-1.5">
            <p class="text-sm font-semibold leading-snug text-white">
              {{ activeCard.result.meaning }}
            </p>
            <p class="text-xs text-slate-400">
              <span class="font-bold uppercase tracking-wider text-slate-500">Base form:</span>
              <span class="ml-1.5 text-slate-200">{{ activeCard.result.base_form }}</span>
            </p>
          </div>
        </div>

        <div class="mt-3 flex items-center justify-between gap-2 border-t border-white/10 pt-2.5">
          <button
            type="button"
            :disabled="isTranslating"
            class="flex min-h-[40px] flex-1 items-center justify-center gap-2 rounded-xl border border-amber-400/30 bg-amber-500/10 px-3 py-2 text-xs font-bold uppercase tracking-wider text-amber-200 transition-colors hover:bg-amber-500/20 disabled:opacity-50 cursor-pointer"
            @click="handleTranslateBubble"
          >
            <Loader2 v-if="isTranslating" class="h-3.5 w-3.5 animate-spin" />
            <Languages v-else class="h-3.5 w-3.5" />
            <span>
              {{
                isTranslating
                  ? 'Translating…'
                  : isBubbleTranslated
                    ? 'Hide bubble translation'
                    : 'Translate bubble'
              }}
            </span>
          </button>
        </div>
    </div>
  </Teleport>
</template>
