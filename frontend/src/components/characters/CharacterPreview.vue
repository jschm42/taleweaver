<script setup lang="ts">
/**
 * The larger look at a library character while its tile is hovered or focused: a fixed-size
 * portrait card whose lower part carries, over a fade, name, role, tags, the vitals and the bio
 * (cut to `BIO_LIMIT` characters and to six lines).
 * It floats beside the tile (right if there is room, else left) and never takes the pointer, so
 * the tile stays clickable. Shown only after a short delay, so sweeping across the grid stays calm.
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { UserRound } from 'lucide-vue-next'
import type { LibraryCharacter } from '@/types/heroes'
import UiBadge from '@/components/ui/UiBadge.vue'
import { shortBio } from './characterFilter'

const props = defineProps<{
  character: LibraryCharacter | null
  anchor: HTMLElement | null
  portrait: string
}>()

const WIDTH = 352
/** A fixed 3:4 card: the text lies over the lower part of the portrait. */
const HEIGHT = Math.round((WIDTH * 4) / 3)
const GAP = 12
const MARGIN = 12
const DELAY_MS = 250

const visible = ref(false)
const position = ref({ left: 0, top: 0 })
let timer: ReturnType<typeof setTimeout> | undefined

const bio = computed(() => (props.character ? shortBio(props.character) : ''))
const vitals = computed(() => {
  const sheet = props.character?.sheet
  if (!sheet) return []
  return [
    { label: 'HP', value: sheet.hp },
    { label: 'STA', value: sheet.stamina },
    { label: 'MP', value: sheet.mana },
  ]
})

function place(anchor: HTMLElement): void {
  const rect = anchor.getBoundingClientRect()
  const fitsRight = rect.right + GAP + WIDTH <= window.innerWidth - MARGIN
  const left = fitsRight ? rect.right + GAP : Math.max(MARGIN, rect.left - GAP - WIDTH)
  const top = Math.min(Math.max(MARGIN, rect.top), window.innerHeight - HEIGHT - MARGIN)
  position.value = { left, top: Math.max(MARGIN, top) }
}

function hide(): void {
  clearTimeout(timer)
  visible.value = false
}

watch(
  () => [props.character, props.anchor] as const,
  ([character, anchor]) => {
    hide()
    if (!character || !anchor || !window.matchMedia('(hover: hover)').matches) return
    timer = setTimeout(() => {
      place(anchor)
      visible.value = true
    }, DELAY_MS)
  },
)

window.addEventListener('scroll', hide, true)
onBeforeUnmount(() => {
  hide()
  window.removeEventListener('scroll', hide, true)
})
</script>

<template>
  <Teleport to="body">
    <Transition
      enter-active-class="transition duration-150 ease-out"
      enter-from-class="opacity-0 translate-y-1"
      leave-active-class="transition duration-100 ease-in"
      leave-to-class="opacity-0"
    >
      <div
        v-if="visible && props.character"
        class="wb-root pointer-events-none fixed z-50 overflow-hidden rounded-xl border border-wb-line bg-wb-raised shadow-wb-float"
        :style="{ left: `${position.left}px`, top: `${position.top}px`, width: `${WIDTH}px`, height: `${HEIGHT}px` }"
        aria-hidden="true"
      >
        <img v-if="props.portrait" :src="props.portrait" alt="" class="absolute inset-0 h-full w-full object-cover object-top" />
        <span v-else class="absolute inset-0 flex items-start justify-center pt-[20%]"><UserRound class="h-16 w-16 text-wb-faint" /></span>
        <div class="wb-on-image absolute inset-x-0 bottom-0 space-y-2 bg-gradient-to-t from-wb-canvas via-wb-canvas/90 to-transparent px-4 pb-4 pt-24">
          <div>
            <p class="wb-title truncate text-wb-strong">{{ props.character.sheet.name || 'Unnamed' }}</p>
            <p class="wb-body text-wb-muted">{{ props.character.sheet.role || 'No role' }}</p>
          </div>
          <div v-if="props.character.sheet.tags.length" class="flex flex-wrap gap-1">
            <UiBadge v-for="tag in props.character.sheet.tags" :key="tag">{{ tag }}</UiBadge>
          </div>
          <dl class="flex gap-4">
            <div v-for="vital in vitals" :key="vital.label" class="flex items-baseline gap-1">
              <dt class="wb-label text-wb-faint">{{ vital.label }}</dt>
              <dd class="wb-body tabular-nums text-wb-strong">{{ vital.value }}</dd>
            </div>
          </dl>
          <p v-if="bio" class="wb-body line-clamp-6 text-wb-body">{{ bio }}</p>
          <p v-else class="wb-hint">No backstory yet.</p>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
