<script setup lang="ts">
/**
 * BuzzHintOverlay — Buzz the fairy flies into the play view, asks which hint the player wants,
 * tells it in a speech bubble and flies off. State and speech: composables/useBuzzHint.ts.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useDialogSkin } from '@/skins/dialogSkin'
import type { BuzzPhase } from '@/composables/useBuzzHint'
import type { HintLevel, HintOffer } from '@/services/hintService'
import { BUZZ_LINES } from '@/utils/buzz'
import buzzArt from '@/assets/buzz/buzz.webp'

const props = defineProps<{
  phase: BuzzPhase
  line: string
  offer: HintOffer | null
  error: string
}>()

const emit = defineEmits<{
  choose: [level: HintLevel]
  repeat: []
  /** The player scrolls or touches the hint: Buzz must not leave by himself. */
  stay: []
  close: []
}>()

const { activeSkin, skinStyle } = useDialogSkin()
const bubbleRef = ref<HTMLElement | null>(null)

const CHOICES: { level: HintLevel; label: string; text: string }[] = [
  { level: 'brief', label: 'Brief hint', text: 'A nudge in the right direction' },
  { level: 'detailed', label: 'Detailed hint', text: 'What to do next, step by step' },
]

const isOpen = computed((): boolean => props.phase !== 'hidden')
const shownLine = computed((): string => (props.phase === 'thinking' ? BUZZ_LINES.thinking : props.line))
const canChoose = computed((): boolean => props.phase === 'asking' && Boolean(props.offer?.available))

watch(
  () => props.phase,
  async (phase) => {
    if (phase === 'hidden') return
    await nextTick()
    bubbleRef.value?.focus({ preventScroll: true })
  },
)

function trapFocus(event: KeyboardEvent): void {
  const bubble = bubbleRef.value
  if (!bubble) return
  const buttons = Array.from(bubble.querySelectorAll<HTMLButtonElement>('button:not(:disabled)'))
  const edge = event.shiftKey ? buttons[0] : buttons[buttons.length - 1]
  const inside = bubble.contains(document.activeElement)
  if (inside && document.activeElement !== edge && !(event.shiftKey && document.activeElement === bubble)) return
  event.preventDefault()
  const target = event.shiftKey ? buttons[buttons.length - 1] : buttons[0]
  ;(target ?? bubble).focus()
}

function onKeydown(event: KeyboardEvent): void {
  if (!isOpen.value) return
  if (event.key === 'Tab') trapFocus(event)
  if (event.key !== 'Escape') return
  event.preventDefault()
  event.stopPropagation()
  emit('close')
}

onMounted(() => window.addEventListener('keydown', onKeydown, true))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown, true))
</script>

<template>
  <Teleport to="body">
    <Transition name="buzz">
      <div
        v-if="isOpen"
        class="tw-skin buzz-stage fixed inset-0 z-[75]"
        :data-skin="activeSkin"
        :style="skinStyle"
        role="dialog"
        aria-modal="true"
        aria-label="Buzz, the hint fairy"
      >
        <div
          ref="bubbleRef"
          class="tw-bubble buzz-bubble"
          :class="{ 'is-thinking': phase === 'thinking' }"
          tabindex="-1"
          @pointerdown="emit('stay')"
          @wheel.passive="emit('stay')"
        >
          <p class="buzz-name">Buzz</p>
          <p class="tw-bubble-text buzz-line" aria-live="polite">{{ shownLine }}</p>
          <p v-if="error" class="buzz-error" role="alert">{{ error }}</p>

          <div v-if="canChoose" class="buzz-choices">
            <button
              v-for="choice in CHOICES"
              :key="choice.level"
              type="button"
              class="buzz-choice"
              @click="emit('choose', choice.level)"
            >
              <span>
                <span class="buzz-choice-label">{{ choice.label }}</span>
                <span class="buzz-choice-text">{{ choice.text }}</span>
              </span>
              <span class="buzz-price">−{{ offer?.costs[choice.level] }} XP</span>
            </button>
            <button v-if="offer?.last_hint" type="button" class="buzz-choice" @click="emit('repeat')">
              <span>
                <span class="buzz-choice-label">Tell me again</span>
                <span class="buzz-choice-text">The last hint of this chapter</span>
              </span>
              <span class="buzz-price">Free</span>
            </button>
          </div>

          <div class="buzz-foot">
            <span v-if="canChoose" class="buzz-xp">You have {{ offer?.current_xp }} XP</span>
            <button v-if="phase !== 'thinking'" type="button" class="buzz-leave" @click="emit('close')">
              {{ phase === 'telling' ? 'Thanks, Buzz!' : 'No, thanks' }}
            </button>
          </div>
        </div>
        <div class="buzz-figure" aria-hidden="true">
          <img :src="buzzArt" alt="" class="buzz-art" draggable="false" />
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.buzz-stage {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: clamp(0.5rem, 2vw, 2rem);
  padding: 1rem;
  overflow: hidden;
  background: radial-gradient(
    circle at 65% 50%,
    color-mix(in srgb, var(--tw-overlay-bg) 45%, transparent),
    color-mix(in srgb, var(--tw-overlay-bg) 82%, transparent)
  );
}

.buzz-figure {
  flex: 0 1 auto;
  width: min(38vw, 30rem, 78dvh);
  animation: buzz-hover 3.6s ease-in-out infinite;
  filter: drop-shadow(0 18px 30px rgba(0, 0, 0, 0.55)) drop-shadow(0 0 26px rgba(255, 214, 130, 0.35));
  pointer-events: none;
  user-select: none;
}

.buzz-art {
  display: block;
  width: 100%;
  height: auto;
}

.buzz-bubble {
  display: flex;
  flex-direction: column;
  width: min(30rem, 100%);
  max-height: 100%;
  min-height: 0;
  outline: none;
}

.buzz-name {
  flex: none;
  margin-bottom: 0.25rem;
  font-family: var(--tw-tab-font);
  font-size: 0.8rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  color: color-mix(in srgb, var(--tw-bubble-color) 55%, var(--tw-bubble-ink));
}

.buzz-line {
  min-height: 3rem;
  overflow-y: auto;
  white-space: pre-line;
}

.is-thinking .buzz-line {
  opacity: 0.75;
  animation: buzz-think 1.4s ease-in-out infinite;
}

.buzz-error {
  flex: none;
  margin-top: 0.5rem;
  font-size: 0.85rem;
  font-weight: 700;
}

.buzz-choices {
  flex: none;
  display: grid;
  gap: 0.5rem;
  margin-top: 0.85rem;
}

.buzz-choice {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  min-height: 2.75rem;
  padding: 0.45rem 0.8rem;
  border: 1px solid color-mix(in srgb, var(--tw-bubble-ink) 30%, transparent);
  border-radius: 0.5rem;
  background: color-mix(in srgb, var(--tw-bubble-ink) 6%, transparent);
  color: inherit;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.2s ease, background-color 0.2s ease;
}

.buzz-choice:hover,
.buzz-choice:focus-visible {
  border-color: var(--tw-accent);
  background: color-mix(in srgb, var(--tw-accent) 18%, transparent);
}

.buzz-choice-label,
.buzz-choice-text {
  display: block;
  line-height: 1.3;
}

.buzz-choice-label {
  font-size: 0.95rem;
  font-weight: 700;
}

.buzz-choice-text {
  font-size: 0.78rem;
  opacity: 0.8;
}

.buzz-price {
  flex: none;
  font-size: 0.9rem;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

.buzz-foot {
  flex: none;
  display: flex;
  align-items: center;
  gap: 0.75rem;
  margin-top: 0.6rem;
}

.buzz-xp {
  font-size: 0.78rem;
  opacity: 0.8;
}

.buzz-leave {
  min-height: 2.5rem;
  margin-left: auto;
  padding: 0 0.75rem;
  border-radius: 0.5rem;
  color: inherit;
  font-size: 0.85rem;
  font-weight: 700;
  text-decoration: underline;
  text-underline-offset: 4px;
  cursor: pointer;
}

/* Upright phones and tablets: Buzz hovers above his bubble. */
@media (max-width: 1023px) and (orientation: portrait) {
  .buzz-stage {
    flex-direction: column-reverse;
    justify-content: center;
    gap: 0;
  }

  .buzz-figure {
    width: min(70vw, 40dvh);
    flex: 0 1 auto;
    min-height: 0;
  }

  .buzz-bubble {
    flex: 0 1 auto;
  }
}

/* Upright phones: leave room for a whole detailed hint. */
@media (max-width: 639px) and (orientation: portrait) {
  .buzz-figure {
    width: min(62vw, 31dvh);
  }
}

/* Phones held sideways. */
@media (max-height: 480px) {
  .buzz-stage {
    padding: 0.5rem;
  }

  .buzz-bubble {
    --tw-bubble-pad-y: 0.6rem;
    width: min(28rem, 64vw);
  }

  .buzz-line {
    min-height: 1.5rem;
  }

  .buzz-choices {
    grid-template-columns: 1fr 1fr;
    margin-top: 0.5rem;
  }

  .buzz-choice-text {
    display: none;
  }

  .buzz-foot {
    margin-top: 0.2rem;
  }
}

@keyframes buzz-hover {
  0%,
  100% { transform: translateY(-1.2%) rotate(-1deg); }
  50% { transform: translateY(1.8%) rotate(1.2deg); }
}

@keyframes buzz-think {
  50% { opacity: 0.45; }
}

/* He swoops in from the upper right and leaves the same way. */
.buzz-enter-active { transition: opacity 0.35s ease; }
.buzz-leave-active { transition: opacity 0.35s ease 0.3s; }
.buzz-enter-from,
.buzz-leave-to { opacity: 0; }

.buzz-enter-active .buzz-art { animation: buzz-fly 0.9s cubic-bezier(0.2, 0.8, 0.3, 1.05); }
.buzz-leave-active .buzz-art { animation: buzz-fly 0.65s ease-in reverse forwards; }
.buzz-enter-active .buzz-bubble { transition: opacity 0.3s ease 0.55s; }
.buzz-leave-active .buzz-bubble { transition: opacity 0.2s ease; }
.buzz-enter-from .buzz-bubble,
.buzz-leave-to .buzz-bubble { opacity: 0; }

@keyframes buzz-fly {
  from { transform: translate(70vw, -60vh) rotate(24deg) scale(0.35); }
  to { transform: none; }
}

@media (prefers-reduced-motion: reduce) {
  .buzz-figure,
  .is-thinking .buzz-line,
  .buzz-enter-active .buzz-art,
  .buzz-leave-active .buzz-art { animation: none; }
}
</style>
