<script setup lang="ts">
/**
 * The larger look at a library character while its tile is hovered or focused: a bigger
 * portrait with a fade, name, role, tags, the vitals and the bio cut to `BIO_LIMIT` characters.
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
  // The preview is at most 80vh tall; keep it inside the window.
  const height = Math.min(window.innerHeight * 0.8, 640)
  const top = Math.min(Math.max(MARGIN, rect.top), window.innerHeight - height - MARGIN)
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
        class="wb-root pointer-events-none fixed z-50 flex max-h-[80vh] flex-col overflow-hidden rounded-xl border border-wb-line bg-wb-overlay shadow-wb-float"
        :style="{ left: `${position.left}px`, top: `${position.top}px`, width: `${WIDTH}px` }"
        aria-hidden="true"
      >
        <div class="relative aspect-[4/5] w-full shrink-0 bg-wb-raised">
          <img v-if="props.portrait" :src="props.portrait" alt="" class="h-full w-full object-cover object-top" />
          <span v-else class="flex h-full items-center justify-center"><UserRound class="h-16 w-16 text-wb-faint" /></span>
          <div class="absolute inset-x-0 bottom-0 bg-gradient-to-t from-wb-overlay via-wb-overlay/80 to-transparent px-4 pb-3 pt-20">
            <p class="wb-title truncate text-wb-strong">{{ props.character.sheet.name || 'Unnamed' }}</p>
            <p class="wb-body text-wb-muted">{{ props.character.sheet.role || 'No role' }}</p>
          </div>
        </div>
        <div class="min-h-0 space-y-3 overflow-hidden px-4 pb-4 pt-1">
          <div v-if="props.character.sheet.tags.length" class="flex flex-wrap gap-1">
            <UiBadge v-for="tag in props.character.sheet.tags" :key="tag">{{ tag }}</UiBadge>
          </div>
          <dl class="flex gap-4">
            <div v-for="vital in vitals" :key="vital.label" class="flex items-baseline gap-1">
              <dt class="wb-label text-wb-faint">{{ vital.label }}</dt>
              <dd class="wb-body tabular-nums text-wb-strong">{{ vital.value }}</dd>
            </div>
          </dl>
          <p v-if="bio" class="wb-body text-wb-body">{{ bio }}</p>
          <p v-else class="wb-hint">No backstory yet.</p>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
