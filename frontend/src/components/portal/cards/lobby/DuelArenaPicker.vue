<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Music } from 'lucide-vue-next'
import ArenaEditorModal from '@/components/cards/arenas/ArenaEditorModal.vue'
import { useArenaDeletion } from '@/composables/useArenaDeletion'
import type { DuelArenas } from '@/composables/useDuelArenas'
import type { DuelPreferences } from '@/composables/useDuelPreferences'
import { findSkin } from '@/skins/skinRegistry'
import type { DefaultArena, DuelArena } from '@/types/cardArenas'
import { arenaFloor } from '@/utils/arenaFloor'
import DuelArenaPickerModal from './DuelArenaPickerModal.vue'

/** Where the next duel takes place: shows the chosen arena and opens a tile popup to pick one. */
const props = defineProps<{ state: DuelArenas; preferences: DuelPreferences }>()

const router = useRouter()
const remove = useArenaDeletion(props.state)
const { arenas, defaults, importingDefault, chosen } = props.state
const { arenaId } = props.preferences

const pickerOpen = ref(false)
const editorOpen = ref(false)
const editing = ref<DuelArena | null>(null)

function edit(arena: DuelArena | null): void {
  editing.value = arena
  editorOpen.value = true
}

async function pickDefault(arena: DefaultArena): Promise<void> {
  if (await props.state.importDefault(arena)) pickerOpen.value = false
}

function openLibrary(): void {
  pickerOpen.value = false
  void router.push({ name: 'arenas' })
}
</script>

<template>
  <div class="space-y-3">
    <div class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
      <div class="flex flex-wrap items-baseline gap-x-3">
        <h4 class="text-sm font-semibold text-slate-200">Arena</h4>
        <p class="text-xs text-slate-400">Design, background image and music for this duel.</p>
      </div>
    </div>

    <button
      type="button"
      class="flex w-full items-center gap-4 rounded-2xl border border-white/15 bg-slate-950/75 p-2.5 pr-5 text-left transition hover:border-amber-300/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300"
      :aria-label="`Arena: ${chosen?.name ?? 'Default board'}. Choose another one`"
      @click="pickerOpen = true"
    >
      <span class="relative block h-16 w-28 shrink-0 overflow-hidden rounded-xl border border-white/10" aria-hidden="true">
        <span class="tw-skin tw-duel tw-duel-preview" :data-skin="chosen?.style ?? 'classic'">
          <span v-bind="arenaFloor(chosen?.image_url ?? null)" />
          <span class="tw-duel-preview__cards"><i /><i /><i /></span>
        </span>
      </span>
      <span class="min-w-0 flex-1 space-y-0.5">
        <span class="block truncate text-sm font-bold text-white">{{ chosen?.name ?? 'Default board' }}</span>
        <span class="block text-xs text-slate-400">{{ findSkin(chosen?.style ?? 'classic').label }} design</span>
        <span v-if="chosen" class="flex items-center gap-1 text-xs text-slate-400">
          <Music class="h-3 w-3 shrink-0" aria-hidden="true" />
          <span class="truncate">{{ chosen.music?.name ?? 'No music' }}</span>
        </span>
        <span v-else class="block text-xs text-slate-500">Pick one of your arenas or create a new one</span>
      </span>
      <span class="shrink-0 text-xs font-semibold text-amber-200">Change</span>
    </button>

    <DuelArenaPickerModal
      v-model:open="pickerOpen"
      :arenas="arenas"
      :defaults="defaults"
      :importing-default="importingDefault"
      :selected-id="chosen?.id ?? null"
      @pick="(id) => (arenaId = id)"
      @pick-default="pickDefault"
      @edit="edit"
      @remove="remove"
      @open-library="openLibrary"
    />
    <ArenaEditorModal v-model:open="editorOpen" :arena="editing" @saved="state.saved" />
  </div>
</template>
