<script setup lang="ts">
/**
 * RestOverlay — the hours of a rest pass over the whole screen: sun and moon cross the sky above
 * a landscape of the active skin, and the clock runs to the new time (backwards for an hourglass).
 * Timing: composables/useRestCurtain.ts. Landscapes: restThemes.ts. Spec: docs/specs/resting.md.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { REST_SWEEP_MS } from '@/composables/useRestCurtain'
import { useTouchInput } from '@/composables/useViewport'
import type { SkinId } from '@/skins/skinRegistry'
import { restEnd } from '@/utils/restTime'
import { css, minuteAt, phaseStarts, skyAt, skyJourney, type RestScene } from './restSky'
import { REST_THEMES } from './restThemes'

const props = defineProps<{
  scene: RestScene | null
  /** Dialog skin and accent style: the overlay is rendered outside the skinned root. */
  skin: SkinId
  skinStyle?: Record<string, string>
  twelveHours?: boolean
  reducedMotion?: boolean
}>()

const emit = defineEmits<{ finished: [] }>()

/** The click or key that confirmed the rest must not skip it. */
const SKIP_GUARD_MS = 400
const MAX_PIXEL_RATIO = 2

const isTouch = useTouchInput()
const canvasRef = ref<HTMLCanvasElement | null>(null)
const progress = ref(0)
let startedAt = 0
let frame = 0

const journey = computed(() => (props.scene ? skyJourney(props.scene) : null))
const minute = computed(() => (journey.value ? minuteAt(journey.value, progress.value) : 0))
const clock = computed(() =>
  props.scene?.start_minute == null ? '' : restEnd(Math.floor(minute.value), 0, Boolean(props.twelveHours)))

const title = computed((): string => {
  const scene = props.scene
  if (!scene) return ''
  if (!scene.ticks) return 'You settle down to rest'
  if (scene.ticks < 0) return `Time turns back by ${scene.duration}`
  return scene.item_name ? `${scene.item_name}: ${scene.duration}` : `You rest for ${scene.duration}`
})
const isDisturbed = computed(() => Boolean(props.scene?.interrupted) && progress.value >= 1)

/** Fits the canvas to the screen; returns the drawing size in its own dots. */
function fit(canvas: HTMLCanvasElement, dot?: number): { w: number; h: number } {
  const scale = dot ? 1 / dot : Math.min(window.devicePixelRatio || 1, MAX_PIXEL_RATIO)
  const w = Math.max(1, Math.round(canvas.clientWidth * scale))
  const h = Math.max(1, Math.round(canvas.clientHeight * scale))
  if (canvas.width !== w) canvas.width = w
  if (canvas.height !== h) canvas.height = h
  return { w, h }
}

function paint(seconds: number): void {
  const canvas = canvasRef.value
  const ctx = canvas?.getContext('2d')
  if (!canvas || !ctx) return
  const theme = REST_THEMES[props.skin]
  const { w, h } = fit(canvas, theme.dot)
  const sky = skyAt(minute.value, phaseStarts(props.scene), theme.sky)
  const stage = { ctx, w, h, u: Math.min(w, h) / 100, ground: h * 0.7, time: seconds, sky }
  const air = ctx.createLinearGradient(0, 0, 0, stage.ground)
  air.addColorStop(0, css(sky.top))
  air.addColorStop(1, css(sky.bottom))
  ctx.fillStyle = air
  ctx.fillRect(0, 0, w, h)
  theme.heaven(stage)
  theme.land(stage)
  theme.air?.(stage)
}

function tick(now: number): void {
  if (!props.scene) return
  progress.value = Math.min(1, (now - startedAt) / REST_SWEEP_MS)
  paint((now - startedAt) / 1000)
  frame = window.requestAnimationFrame(tick)
}

async function begin(): Promise<void> {
  window.cancelAnimationFrame(frame)
  if (!props.scene) return
  startedAt = performance.now()
  progress.value = props.reducedMotion ? 1 : 0
  await nextTick()
  if (props.reducedMotion) paint(0)
  else frame = window.requestAnimationFrame(tick)
}

function skip(): void {
  if (props.scene && performance.now() - startedAt > SKIP_GUARD_MS) emit('finished')
}

function onKeydown(event: KeyboardEvent): void {
  if (!props.scene || !['Escape', ' ', 'Enter'].includes(event.key)) return
  event.preventDefault()
  event.stopPropagation()
  if (!event.repeat) skip()
}

watch(() => props.scene, begin)
onMounted(() => window.addEventListener('keydown', onKeydown, true))
onBeforeUnmount(() => {
  window.cancelAnimationFrame(frame)
  window.removeEventListener('keydown', onKeydown, true)
})
</script>

<template>
  <Transition name="rest-fade">
    <div
      v-if="scene"
      class="tw-skin tw-overlay rest-overlay fixed inset-0 z-[115] cursor-pointer select-none overflow-hidden"
      :data-skin="skin"
      :style="skinStyle"
      role="dialog"
      aria-modal="true"
      :aria-label="title"
      @click="skip"
    >
      <canvas
        ref="canvasRef"
        class="absolute inset-0 h-full w-full"
        :class="{ 'rest-pixels': REST_THEMES[skin].dot }"
        aria-hidden="true"
      ></canvas>
      <div class="tw-overlay-texture pointer-events-none absolute inset-0"></div>

      <div class="rest-caption pointer-events-none absolute inset-x-0 bottom-0 flex flex-col items-center justify-center px-5 text-center">
        <p v-if="clock" class="tw-overlay-title rest-clock tabular-nums" aria-hidden="true">{{ clock }}</p>
        <p class="tw-overlay-title rest-title" :class="{ 'is-alone': !clock }">{{ title }}</p>
        <p class="rest-note" :class="{ 'is-shown': isDisturbed }" aria-live="polite">
          {{ isDisturbed ? 'Something interrupts you' : '' }}
        </p>
      </div>
      <p class="tw-overlay-muted rest-skip pointer-events-none absolute bottom-3 right-4 text-xs">
        {{ isTouch ? 'Tap to skip' : 'Click or press Space to skip' }}
      </p>
    </div>
  </Transition>
</template>

<style scoped>
.rest-fade-enter-active { transition: opacity 0.5s ease-out; }
.rest-fade-leave-active { transition: opacity 0.7s ease-in; pointer-events: none; }
.rest-fade-enter-from,
.rest-fade-leave-to { opacity: 0; }

.rest-pixels { image-rendering: pixelated; }

/* The land below the horizon (30% of the height) belongs to the text. */
.rest-caption {
  height: 25%;
  padding-bottom: 1.5rem;
}

.rest-clock {
  font-size: clamp(2.25rem, min(11vw, 11vh), 5.5rem);
  line-height: 1.1;
}

.rest-title {
  font-size: clamp(1rem, min(4.6vw, 4.5vh), 1.75rem);
  line-height: 1.35;
  overflow-wrap: anywhere;
  text-wrap: balance;
}

.rest-title.is-alone { font-size: clamp(1.35rem, min(6.5vw, 8vh), 3rem); }

.rest-note {
  min-height: 1.5em;
  color: var(--tw-overlay-highlight);
  opacity: 0;
  transition: opacity 0.4s;
}

.rest-note.is-shown { opacity: 1; }

/* The cartoon lettering's thick shadow would fill small text. */
[data-skin='toon'] .rest-title:not(.is-alone) { text-shadow: 2px 2px 0 #111111; }

/* Its wallpaper dots would lie over the houses. */
[data-skin='sitcom'] .tw-overlay-texture { display: none; }

/* Press Start 2P runs very wide. */
[data-skin='pixel'] .rest-clock { font-size: clamp(1.75rem, min(8vw, 8vh), 3.5rem); }
[data-skin='pixel'] .rest-title { font-size: clamp(0.7rem, min(3vw, 3vh), 1.1rem); line-height: 1.7; }

@media (max-height: 480px) {
  .rest-caption { padding-bottom: 0.25rem; }
  .rest-note { position: absolute; bottom: 0.5rem; left: 1rem; }
}
</style>
