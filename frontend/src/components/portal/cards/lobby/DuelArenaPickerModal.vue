<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Check, Copy, Music, Pencil, Plus, Swords, Trash2 } from 'lucide-vue-next'
import UiModal from '@/components/ui/UiModal.vue'
import { findSkin } from '@/skins/skinRegistry'
import type { DefaultArena, DuelArena } from '@/types/cardArenas'
import { arenaFloor } from '@/utils/arenaFloor'

/** Popup dialog with arena tiles to pick the arena for the next duel. */
const open = defineModel<boolean>('open', { required: true })

const props = defineProps<{
  arenas: DuelArena[]
  defaults: DefaultArena[]
  importingDefault: string
  selectedId: string | null
}>()

const emit = defineEmits<{
  pick: [id: string]
  pickDefault: [arena: DefaultArena]
  edit: [arena: DuelArena | null]
  remove: [arena: DuelArena]
  openLibrary: []
}>()

const SEARCH_FROM = 9
const search = ref('')
const ownNames = computed(() => new Set(props.arenas.map((arena) => arena.name.trim().toLowerCase())))
const availableDefaults = computed(() => {
  const needle = search.value.trim().toLowerCase()
  return props.defaults.filter((arena) => {
    if (ownNames.value.has(arena.name.trim().toLowerCase())) return false
    if (!needle) return true
    return `${arena.name} ${findSkin(arena.style).label} ${arena.music ?? ''}`.toLowerCase().includes(needle)
  })
})
const visible = computed(() => {
  const needle = search.value.trim().toLowerCase()
  if (!needle) return props.arenas
  return props.arenas.filter((arena) =>
    `${arena.name} ${findSkin(arena.style).label} ${arena.music?.name ?? ''}`.toLowerCase().includes(needle),
  )
})

watch(open, () => {
  search.value = ''
})

function pick(id: string): void {
  emit('pick', id)
  open.value = false
}
</script>

<template>
  <UiModal v-model:open="open" title="Choose an arena" size="xl">
    <div class="space-y-4">
      <input
        v-if="arenas.length >= SEARCH_FROM"
        v-model="search"
        type="search"
        aria-label="Search: Choose an arena"
        placeholder="Search"
        class="w-full rounded-lg border border-white/15 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-amber-300 focus:outline-none"
      />

      <ul class="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-3">
        <li
          v-for="arena in visible"
          :key="arena.id"
          class="flex min-w-0 flex-col overflow-hidden rounded-2xl border-2 bg-slate-900 transition"
          :class="arena.id === selectedId ? 'border-amber-300' : 'border-white/10 hover:border-white/40'"
        >
          <button
            type="button"
            class="group relative block w-full text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-amber-300"
            :aria-pressed="arena.id === selectedId"
            :aria-label="arena.name"
            @click="pick(arena.id)"
          >
            <span class="relative block aspect-video w-full overflow-hidden">
              <span class="tw-skin tw-duel tw-duel-preview" :data-skin="arena.style" aria-hidden="true">
                <span v-bind="arenaFloor(arena.image_url)" />
                <span class="tw-duel-preview__cards"><i /><i /><i /></span>
              </span>
              <span
                v-if="arena.id === selectedId"
                class="absolute right-2 top-2 rounded-full bg-amber-300 p-1 text-slate-950"
              >
                <Check class="h-4 w-4" aria-hidden="true" />
              </span>
            </span>
            <span class="block space-y-0.5 p-3 pb-2">
              <span class="block truncate text-sm font-bold text-white">{{ arena.name }}</span>
              <span class="block text-xs text-slate-400">{{ findSkin(arena.style).label }} design</span>
            </span>
          </button>
          <div class="flex items-center gap-1 border-t border-white/5 px-3 py-1.5 text-slate-400">
            <span class="flex min-w-0 flex-1 items-center gap-1 text-xs">
              <Music class="h-3 w-3 shrink-0" aria-hidden="true" />
              <span class="truncate">{{ arena.music?.name ?? 'No music' }}</span>
            </span>
            <button
              type="button"
              class="rounded-lg p-1.5 hover:bg-white/10 hover:text-white"
              :aria-label="`Edit the arena ${arena.name}`"
              @click="emit('edit', arena)"
            >
              <Pencil class="h-3.5 w-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              class="rounded-lg p-1.5 hover:bg-white/10 hover:text-rose-300"
              :aria-label="`Delete the arena ${arena.name}`"
              @click="emit('remove', arena)"
            >
              <Trash2 class="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </li>

        <li v-if="!search.trim()">
          <button
            type="button"
            class="flex h-full min-h-[140px] w-full flex-col items-center justify-center gap-1.5 rounded-2xl border-2 border-dashed border-white/15 p-4 text-sm font-semibold text-slate-300 transition hover:border-white/40 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300"
            @click="emit('edit', null)"
          >
            <Plus class="h-5 w-5" aria-hidden="true" /> New arena
          </button>
        </li>
      </ul>

      <p v-if="(arenas.length || availableDefaults.length) && !visible.length && !availableDefaults.length" class="py-6 text-center text-sm text-slate-400">
        Nothing matches your search.
      </p>

      <section v-if="availableDefaults.length" class="space-y-2 border-t border-white/10 pt-3">
        <div>
          <h4 class="text-xs font-semibold uppercase tracking-wide text-slate-300">Default arenas</h4>
          <p class="text-xs text-slate-400">Click to add an own copy and use it for this duel.</p>
        </div>
        <ul class="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-3">
          <li
            v-for="arena in availableDefaults"
            :key="arena.key"
            class="overflow-hidden rounded-2xl border-2 border-white/10 bg-slate-900 transition hover:border-amber-300/60"
          >
            <button
              type="button"
              class="block w-full text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-amber-300 disabled:opacity-50"
              :disabled="importingDefault !== ''"
              @click="emit('pickDefault', arena)"
            >
              <span class="relative block aspect-video w-full overflow-hidden">
                <span class="tw-skin tw-duel tw-duel-preview" :data-skin="arena.style" aria-hidden="true">
                  <span v-bind="arenaFloor(arena.image_url)" />
                  <span class="tw-duel-preview__cards"><i /><i /><i /></span>
                </span>
                <span class="absolute left-2 top-2 inline-flex items-center gap-1 rounded-full bg-slate-950/80 px-2 py-0.5 text-xs font-semibold text-amber-200">
                  <Copy class="h-3 w-3" aria-hidden="true" />
                  {{ importingDefault === arena.key ? 'Adding...' : 'Default' }}
                </span>
              </span>
              <span class="block space-y-0.5 p-3">
                <span class="block truncate text-sm font-bold text-white">{{ arena.name }}</span>
                <span class="block text-xs text-slate-400">{{ findSkin(arena.style).label }} design</span>
              </span>
            </button>
          </li>
        </ul>
      </section>

      <div class="flex flex-wrap items-center justify-between gap-2 border-t border-white/10 pt-3">
        <p v-if="!arenas.length && !availableDefaults.length" class="text-xs text-slate-400">
          You have no arenas yet. Create one or copy a default arena from My arenas.
        </p>
        <span v-else />
        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-lg border border-white/15 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-white/10"
          @click="emit('openLibrary')"
        >
          <Swords class="h-3.5 w-3.5" aria-hidden="true" /> Open My arenas
        </button>
      </div>
    </div>
  </UiModal>
</template>
