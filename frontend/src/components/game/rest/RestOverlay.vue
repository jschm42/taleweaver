<script setup lang="ts">
/**
 * RestOverlay — the hours of a rest pass over the whole screen: an hourglass sways in front of a
 * drifting pattern of the active skin, sun and moon wander around it and the clock runs to the new
 * time (everything backwards when time turns back). Timing: composables/useRestCurtain.ts.
 * Patterns and colors: restThemes.ts. Spec: docs/specs/resting.md.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { REST_SWEEP_MS } from '@/composables/useRestCurtain'
import { useTouchInput } from '@/composables/useViewport'
import type { SkinId } from '@/skins/skinRegistry'
import { restEnd } from '@/utils/restTime'
import hourglassUrl from '@/assets/rest/hourglass.webp'
import pixelHourglassUrl from '@/assets/rest/hourglass-pixel.webp'
import { lightAt, minuteAt, phaseStarts, skyJourney, sunAngle, trailAt, type RestScene } from './restSky'
import { paintSand } from './restSand'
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
const HOUR_MARKS = Array.from({ length: 24 }, (_, hour) => hour * 15)

const isTouch = useTouchInput()
const canvasRef = ref<HTMLCanvasElement | null>(null)
const progress = ref(0)
let startedAt = 0
let frame = 0

const journey = computed(() => (props.scene ? skyJourney(props.scene) : null))
const minute = computed(() => (journey.value ? minuteAt(journey.value, progress.value) : 0))
const clock = computed(() =>
  props.scene?.start_minute == null ? '' : restEnd(Math.floor(minute.value), 0, Boolean(props.twelveHours)))

const sun = computed(() => sunAngle(minute.value))
const trail = computed(() => (journey.value ? trailAt(journey.value, progress.value) : { from: 0, length: 0 }))
const hourglass = computed(() => (props.skin === 'pixel' ? pixelHourglassUrl : hourglassUrl))
const look = computed(() => {
  const theme = REST_THEMES[props.skin]
  return {
    '--rest-light': lightAt(minute.value, phaseStarts(props.scene), theme.light),
    '--rest-pattern': theme.pattern,
    '--rest-tile-w': `${theme.tile[0]}px`,
    '--rest-tile-h': `${theme.tile[1]}px`,
    '--rest-hourglass': `url("${hourglass.value}")`,
  }
})

const title = computed((): string => {
  const scene = props.scene
  if (!scene) return ''
  if (!scene.ticks) return 'You settle down to rest'
  if (scene.ticks < 0) return `Time turns back by ${scene.duration}`
  return scene.item_name ? `${scene.item_name}: ${scene.duration}` : `You rest for ${scene.duration}`
})
const isDisturbed = computed(() => Boolean(props.scene?.interrupted) && progress.value >= 1)

function tick(now: number): void {
  if (!props.scene) return
  progress.value = Math.min(1, (now - startedAt) / REST_SWEEP_MS)
  if (canvasRef.value) paintSand(canvasRef.value, (now - startedAt) / 1000, props.scene.ticks < 0)
  frame = window.requestAnimationFrame(tick)
}

async function begin(): Promise<void> {
  window.cancelAnimationFrame(frame)
  if (!props.scene) return
  startedAt = performance.now()
  progress.value = props.reducedMotion ? 1 : 0
  if (props.reducedMotion) return
  await nextTick()
  frame = window.requestAnimationFrame(tick)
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
onMounted(() => {
  window.addEventListener('keydown', onKeydown, true)
  // Ready before the first rest, so the hourglass does not pop in late.
  new Image().src = hourglass.value
})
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
      :class="{ 'is-still': reducedMotion, 'is-reversed': scene.ticks < 0 }"
      :style="[skinStyle, look]"
      role="dialog"
      aria-modal="true"
      :aria-label="title"
      @click="skip"
    >
      <div class="rest-light absolute inset-0"></div>
      <div class="rest-vignette absolute inset-0"><div class="rest-pattern absolute"></div></div>
      <div class="tw-overlay-texture pointer-events-none absolute inset-0"></div>

      <div class="rest-dial pointer-events-none absolute" aria-hidden="true">
        <svg viewBox="-100 -100 200 200" class="absolute inset-0 h-full w-full overflow-visible">
          <circle r="90" class="rest-ring" />
          <line
            v-for="mark in HOUR_MARKS"
            :key="mark"
            y1="-86"
            :y2="mark % 90 ? -83 : -79"
            class="rest-ring"
            :transform="`rotate(${mark})`"
          />
          <circle
            r="90"
            pathLength="360"
            class="rest-trail"
            :stroke-dasharray="`${trail.length} 720`"
            :transform="`rotate(${trail.from - 90})`"
          />
          <g :transform="`rotate(${sun})`">
            <g transform="translate(0 -90)" class="rest-sun">
              <circle r="5" />
              <path
                v-for="ray in 8"
                :key="ray"
                d="M-1.4 -6.6L0 -10.5L1.4 -6.6z"
                :transform="`rotate(${ray * 45})`"
              />
            </g>
          </g>
          <g :transform="`rotate(${sun + 180}) translate(0 -90) rotate(${-sun - 180})`">
            <path class="rest-moon" d="M2.500 -7.500A7.800 7.800 0 1 0 2.500 7.500A6.300 6.300 0 1 1 2.500 -7.500z" />
          </g>
        </svg>
        <div class="rest-hourglass absolute">
          <div class="rest-halo absolute inset-0"></div>
          <img :src="hourglass" alt="" draggable="false" class="absolute inset-0 h-full w-full" />
          <canvas ref="canvasRef" class="rest-sand absolute"></canvas>
        </div>
      </div>

      <div class="rest-caption pointer-events-none absolute flex flex-col items-center justify-center px-5 text-center">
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

/* The light of the hour around the hourglass, in the darkness of the skin's overlays. */
.rest-light {
  background: radial-gradient(
    circle at var(--rest-x) var(--rest-y),
    color-mix(in srgb, var(--rest-light) 62%, var(--tw-overlay-bg)),
    color-mix(in srgb, var(--rest-light) 24%, var(--tw-overlay-bg)) calc(var(--rest-dial) * 0.85),
    var(--tw-overlay-bg) 95vmax
  );
}

.rest-vignette {
  overflow: hidden;
  opacity: 0.3;
  mask-image: radial-gradient(circle at var(--rest-x) var(--rest-y), #000 20vmin, rgba(0, 0, 0, 0.45) 75vmax);
}

/* One tile larger than the screen, so it can drift by a tile without an edge. */
.rest-pattern {
  inset: calc(-1 * var(--rest-tile-h)) 0 0 calc(-1 * var(--rest-tile-w));
  background: var(--tw-overlay-accent);
  mask-image: var(--rest-pattern);
  mask-size: var(--rest-tile-w) var(--rest-tile-h);
  animation: rest-drift 9s linear infinite;
  will-change: transform;
}

@keyframes rest-drift {
  to { transform: translate(var(--rest-tile-w), var(--rest-tile-h)); }
}

.rest-overlay {
  --rest-dial: min(94vw, 64vh);
  --rest-top: 3vh;
  --rest-x: 50%;
  --rest-y: calc(var(--rest-top) + var(--rest-dial) / 2);
}

.rest-dial {
  left: var(--rest-x);
  top: var(--rest-y);
  width: var(--rest-dial);
  height: var(--rest-dial);
  transform: translate(-50%, -50%);
}

.rest-ring { fill: none; stroke: var(--tw-overlay-ink); stroke-width: 0.6; opacity: 0.45; }
.rest-trail { fill: none; stroke: var(--tw-overlay-highlight); stroke-width: 1.8; }
.rest-sun { fill: var(--tw-overlay-highlight); stroke: var(--tw-overlay-bg); stroke-width: 0.4; }
.rest-moon { fill: #eef2ff; stroke: var(--tw-overlay-bg); stroke-width: 0.4; }

/* The picture is 9:16 with the hourglass a little right of and above its middle. */
.rest-hourglass {
  height: 86%;
  aspect-ratio: 9 / 16;
  left: 50%;
  top: 50%;
  margin-left: -25.5%;
  transform: translateY(-47.8%) rotate(0deg);
  transform-origin: 52.8% 47.8%;
  animation: rest-sway 5s ease-in-out infinite;
  will-change: transform;
}

@keyframes rest-sway {
  0%, 100% { transform: translateY(-47.8%) rotate(0deg); }
  25% { transform: translateY(-48.8%) rotate(2.6deg); }
  75% { transform: translateY(-48.8%) rotate(-2.6deg); }
}

/* The silhouette of the hourglass, blurred: a glow that follows its shape. */
.rest-halo { filter: blur(calc(var(--rest-dial) * 0.035)); animation: rest-glow 2.5s ease-in-out infinite; }
.rest-halo::before {
  content: '';
  position: absolute;
  inset: 0;
  background: var(--tw-overlay-highlight);
  mask: var(--rest-hourglass) center / 100% 100% no-repeat;
}

@keyframes rest-glow {
  0%, 100% { opacity: 0.55; }
  50% { opacity: 1; }
}

/* Where the sand falls through the lower glass. */
.rest-sand { left: 46.8%; top: 53.9%; width: 12%; height: 14%; }

.is-reversed .rest-pattern { animation-direction: reverse; }
.is-still :is(.rest-pattern, .rest-hourglass, .rest-halo) { animation: none; }
[data-skin='pixel'] .rest-hourglass img { image-rendering: pixelated; }

.rest-caption {
  inset: calc(var(--rest-top) + var(--rest-dial)) 0 0;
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

/* Their dots would lie across the pattern. */
:is([data-skin='sitcom'], [data-skin='toon']) .tw-overlay-texture { display: none; }

/* Press Start 2P runs very wide. */
[data-skin='pixel'] .rest-clock { font-size: clamp(1.75rem, min(8vw, 8vh), 3.5rem); }
[data-skin='pixel'] .rest-title { font-size: clamp(0.7rem, min(3vw, 3vh), 1.1rem); line-height: 1.7; }

@media (orientation: portrait) {
  .rest-overlay { --rest-top: 12vh; }
}

/* A phone held sideways: text beside the hourglass. */
@media (max-height: 480px) {
  .rest-overlay {
    --rest-dial: min(94vh, 46vw);
    --rest-x: 27%;
    --rest-y: 50%;
  }
  .rest-caption { inset: 0 0 0 52%; padding-bottom: 0; }
  .rest-clock { font-size: clamp(2.25rem, 20vh, 5rem); }
  .rest-title { font-size: clamp(1rem, 7vh, 1.75rem); }
}
</style>
