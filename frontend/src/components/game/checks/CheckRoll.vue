<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import type { CheckResult } from '@/types'
import DiceBadge from '@/components/game/immersive/dice/DiceBadge.vue'
import { checkSum, checkTitle, gradeLabel } from '@/utils/checkLabels'

/**
 * The d20 of a check: it tumbles, lands on the value the engine rolled and shows the verdict.
 * A click or key skips it; with reduced motion the result is there at once.
 */
const props = defineProps<{ check: CheckResult }>()
const emit = defineEmits<{ done: [] }>()

const TUMBLE_MS = 1100
const VERDICT_MS = 1300
const FACE_MS = 80

const face = ref(20)
const landed = ref(false)
let faceTimer = 0
let phaseTimer = 0
let finished = false

const verdict = computed(() => gradeLabel(props.check.grade))

const finish = (): void => {
  if (finished) return
  finished = true
  emit('done')
}

const land = (): void => {
  window.clearInterval(faceTimer)
  window.clearTimeout(phaseTimer)
  face.value = props.check.roll
  landed.value = true
  phaseTimer = window.setTimeout(finish, VERDICT_MS)
}

/** First press: show the result now. Second press: go on. */
const skip = (): void => (landed.value ? finish() : land())

const onKeyDown = (event: KeyboardEvent): void => {
  if (!['Enter', ' ', 'Escape'].includes(event.key) || event.repeat) return
  event.preventDefault()
  event.stopPropagation()
  skip()
}

onMounted(() => {
  window.addEventListener('keydown', onKeyDown, { capture: true })
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    land()
    return
  }
  faceTimer = window.setInterval(() => {
    face.value = 1 + Math.floor(Math.random() * 20)
  }, FACE_MS)
  phaseTimer = window.setTimeout(land, TUMBLE_MS)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeyDown, { capture: true })
  window.clearInterval(faceTimer)
  window.clearTimeout(phaseTimer)
})
</script>

<template>
  <button type="button" class="tw-check-roll" :class="`is-${landed ? check.grade : 'rolling'}`" @click="skip">
    <DiceBadge
      :value="face"
      :sides="20"
      :is-crit="landed && check.grade === 'critical'"
      :is-fumble="landed && check.grade === 'fumble'"
      still
    />
    <span class="tw-check-roll-text" aria-live="assertive">
      <span>{{ checkTitle(check) }}</span>
      <template v-if="landed">
        <strong>{{ verdict }}</strong>
        <span>{{ checkSum(check) }}</span>
      </template>
    </span>
  </button>
</template>
