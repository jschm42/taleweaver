<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Layers, RefreshCw, Shuffle, UserRound } from 'lucide-vue-next'
import type { UserDeckRecord } from '@/types/cards'
import type { LibraryCharacter } from '@/types/heroes'
import { formatAgeRating } from '@/utils/contentRating'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'

/** One side of the coming duel: the portrait fills the tile, the deck sits on top of it. */
const props = defineProps<{
  side: 'player' | 'opponent'
  character: LibraryCharacter | null
  /** Null = the opponent draws a random starter deck. */
  deck: UserDeckRecord | null
  note?: string
}>()

defineEmits<{ pickCharacter: []; pickDeck: [] }>()

const broken = ref(false)
const isPlayer = computed(() => props.side === 'player')
const name = computed(() => props.character?.sheet.name || 'Unnamed')
const portrait = computed(() => {
  const raw = props.character?.sheet.profile_image
  return !broken.value && raw && hasRenderableImagePath(raw) ? getImageUrl(raw) : null
})
const cover = computed(() => getImageUrl(props.deck?.cover.image_url))

watch(
  () => props.character?.sheet.profile_image,
  () => {
    broken.value = false
  },
)
</script>

<template>
  <article
    class="relative h-[340px] overflow-hidden rounded-3xl border-2 bg-slate-950 shadow-2xl sm:h-[400px]"
    :class="isPlayer ? 'border-emerald-400/45' : 'border-rose-400/45'"
    :aria-label="isPlayer ? 'Your side' : 'Opponent'"
  >
    <button
      type="button"
      class="group absolute inset-0 h-full w-full text-left focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-inset focus-visible:ring-white/60"
      :aria-label="`${isPlayer ? 'Your character' : 'Opponent'}: ${name}. Choose another one`"
      @click="$emit('pickCharacter')"
    >
      <img
        v-if="portrait"
        :src="portrait"
        alt=""
        class="h-full w-full object-cover object-top transition-transform duration-700 group-hover:scale-105 motion-reduce:transition-none"
        @error="broken = true"
      />
      <span
        v-else
        class="flex h-full w-full items-center justify-center bg-gradient-to-b"
        :class="isPlayer ? 'from-emerald-950 to-slate-950 text-emerald-300/30' : 'from-rose-950 to-slate-950 text-rose-300/30'"
      >
        <UserRound class="mb-24 h-32 w-32" aria-hidden="true" />
      </span>
      <span class="absolute inset-0 bg-gradient-to-t from-slate-950 via-slate-950/25 to-slate-950/30" aria-hidden="true" />
      <span
        class="absolute top-4 inline-flex items-center gap-1.5 rounded-full bg-slate-950/75 px-3 py-1.5 text-xs font-semibold text-slate-100 group-hover:bg-slate-900"
        :class="isPlayer ? 'right-4' : 'left-4'"
      >
        <RefreshCw class="h-3.5 w-3.5" aria-hidden="true" /> Change
      </span>
    </button>

    <span
      class="pointer-events-none absolute top-4 rounded-full px-3 py-1.5 text-xs font-bold"
      :class="isPlayer ? 'left-4 bg-emerald-400 text-emerald-950' : 'right-4 bg-rose-400 text-rose-950'"
    >
      {{ isPlayer ? 'You' : 'Opponent' }}
    </span>

    <div
      class="pointer-events-none absolute inset-x-0 bottom-0 space-y-3 p-4 sm:p-5"
      :class="isPlayer ? '' : 'md:text-right'"
    >
      <div>
        <h3 class="font-fantasy text-2xl font-bold leading-tight text-white drop-shadow sm:text-3xl">{{ name }}</h3>
        <p v-if="character?.sheet.role" class="line-clamp-1 text-sm text-slate-300">{{ character.sheet.role }}</p>
        <p v-if="note" class="text-sm text-slate-400">{{ note }}</p>
      </div>
      <button
        type="button"
        class="pointer-events-auto flex w-full items-center gap-3 rounded-2xl border border-white/15 bg-slate-950/85 p-2 pr-4 text-left transition hover:border-amber-300/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300"
        :aria-label="`${isPlayer ? 'Your deck' : 'Opponent deck'}: ${deck?.name ?? 'random starter deck'}. Choose another one`"
        @click="$emit('pickDeck')"
      >
        <img v-if="cover" :src="cover" alt="" class="h-16 w-11 shrink-0 rounded-lg object-cover" />
        <span v-else class="flex h-16 w-11 shrink-0 items-center justify-center rounded-lg bg-white/10 text-amber-200">
          <component :is="deck ? Layers : Shuffle" class="h-5 w-5" aria-hidden="true" />
        </span>
        <span class="min-w-0 flex-1">
          <span class="block text-xs text-slate-400">
            Deck<template v-if="deck?.age_rating != null"> · {{ formatAgeRating(deck.age_rating) }}</template><template v-if="deck">, power {{ deck.validation.power }}</template>
          </span>
          <span class="block truncate text-sm font-bold text-white">{{ deck?.name ?? 'Random starter deck' }}</span>
        </span>
        <span class="shrink-0 text-xs font-semibold text-amber-200">Change</span>
      </button>
    </div>
  </article>
</template>
