<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, Music, Pencil, Plus, Trash2 } from 'lucide-vue-next'
import ArenaEditorModal from '@/components/cards/arenas/ArenaEditorModal.vue'
import type { DuelArenas } from '@/composables/useDuelArenas'
import type { DuelPreferences } from '@/composables/useDuelPreferences'
import { useConfirm } from '@/composables/useDialogs'
import type { SkinId } from '@/skins/skinRegistry'
import type { DuelArena } from '@/types/cardArenas'
import { arenaFloor } from '@/utils/arenaFloor'
import DuelArenaStylePicker from './DuelArenaStylePicker.vue'

/** Where the next duel takes place: an own arena, or one of the plain designs. */
const props = defineProps<{ state: DuelArenas; preferences: DuelPreferences }>()

const confirm = useConfirm()
const { arenas, chosen } = props.state
const { arenaId, arenaStyle } = props.preferences

const editorOpen = ref(false)
const editing = ref<DuelArena | null>(null)

const plainDesign = computed<SkinId | null>({
  get: () => (chosen.value ? null : arenaStyle.value),
  set: (id) => {
    if (!id) return
    arenaId.value = ''
    arenaStyle.value = id
  },
})

function edit(arena: DuelArena | null): void {
  editing.value = arena
  editorOpen.value = true
}

async function remove(arena: DuelArena): Promise<void> {
  const agreed = await confirm({
    title: `Delete the arena "${arena.name}"?`,
    message: 'Its background image is deleted. Running duels in it go on in a plain design. Your music stays.',
    confirmLabel: 'Delete arena',
    danger: true,
  })
  if (agreed) await props.state.remove(arena)
}
</script>

<template>
  <div class="space-y-6">
    <div class="space-y-3">
      <div class="flex flex-wrap items-baseline gap-x-3">
        <h4 class="text-sm font-semibold text-slate-200">Your arenas</h4>
        <p class="text-xs text-slate-400">A design with your own background image and music.</p>
      </div>
      <ul class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
        <li v-for="arena in arenas" :key="arena.id" class="min-w-0">
          <button
            type="button"
            :aria-pressed="chosen?.id === arena.id"
            :aria-label="arena.name"
            class="relative block aspect-video w-full overflow-hidden rounded-xl border-2 transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300"
            :class="chosen?.id === arena.id ? 'border-amber-300' : 'border-white/10 hover:border-white/40'"
            @click="arenaId = arena.id"
          >
            <span class="tw-skin tw-duel tw-duel-preview" :data-skin="arena.style" aria-hidden="true">
              <span v-bind="arenaFloor(arena.image_url)" />
              <span class="tw-duel-preview__cards"><i /><i /><i /></span>
              <span class="tw-duel-preview__label">{{ arena.name }}</span>
            </span>
            <span v-if="chosen?.id === arena.id" class="absolute right-1 top-1 rounded-full bg-amber-300 p-0.5 text-slate-950">
              <Check class="h-3 w-3" aria-hidden="true" />
            </span>
          </button>
          <div class="mt-1 flex items-center gap-1 text-slate-400">
            <span class="flex min-w-0 flex-1 items-center gap-1 text-xs">
              <Music class="h-3 w-3 shrink-0" aria-hidden="true" />
              <span class="truncate">{{ arena.music?.name ?? 'No music' }}</span>
            </span>
            <button
              type="button"
              class="rounded-lg p-1.5 hover:bg-white/10 hover:text-white"
              :aria-label="`Edit the arena ${arena.name}`"
              @click="edit(arena)"
            >
              <Pencil class="h-3.5 w-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              class="rounded-lg p-1.5 hover:bg-white/10 hover:text-rose-300"
              :aria-label="`Delete the arena ${arena.name}`"
              @click="remove(arena)"
            >
              <Trash2 class="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </li>
        <li>
          <button
            type="button"
            class="flex aspect-video w-full flex-col items-center justify-center gap-1 rounded-xl border-2 border-dashed border-white/15 text-sm font-semibold text-slate-300 transition hover:border-white/40 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300"
            @click="edit(null)"
          >
            <Plus class="h-5 w-5" aria-hidden="true" /> New arena
          </button>
        </li>
      </ul>
    </div>
    <DuelArenaStylePicker v-model="plainDesign" label="Plain designs" />
    <ArenaEditorModal v-model:open="editorOpen" :arena="editing" @saved="state.saved" />
  </div>
</template>
