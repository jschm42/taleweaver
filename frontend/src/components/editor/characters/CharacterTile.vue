<script setup lang="ts">
/** One NPC card of the Characters page with its menu; a click on the card opens the details. Companions get a sky-blue ring. */
import { computed } from 'vue'
import { Brain, MoreVertical } from 'lucide-vue-next'
import type { TileSize } from '@/composables/editor/useListState'
import { getItemIcon } from '@/utils/game_icons'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiMenu, { type MenuItem } from '@/components/ui/UiMenu.vue'
import { isPoolNpc } from '@/components/editor/entity/poolNpc'
import { isCompanion, startsInParty } from './characterList'

const props = defineProps<{
  npc: any
  size: TileSize
  menu: MenuItem[]
  hasScript: boolean
  isGenerating: boolean
  /** HP, killable and movement (not in chat mode). */
  showStats: boolean
  /** Named only where the cards are not grouped by scene. */
  sceneLabel?: string
  imageUrl: (path: string | null | undefined) => string
}>()
const emit = defineEmits<{ open: []; hover: [event: MouseEvent]; leave: [] }>()

function open(): void {
  // The card unmounts without a mouseleave, so the tooltip is closed here.
  emit('leave')
  emit('open')
}

const NAME_CLASS: Record<TileSize, string> = {
  sm: 'text-xs font-black uppercase tracking-wider',
  md: 'text-sm font-bold',
  lg: 'text-base font-bold',
}
const TAG_CLASS: Record<TileSize, string> = { sm: 'text-[8px]', md: 'text-[10px]', lg: 'text-xs' }
const tagClass = computed(() => TAG_CLASS[props.size])
</script>

<template>
  <div
    :class="[
      'relative group aspect-[3/4] bg-slate-900 border rounded-2xl shadow-lg transition-all',
      isCompanion(npc) ? 'border-sky-400/70 ring-2 ring-sky-400/60 ring-offset-2 ring-offset-slate-950' : 'border-white/5',
    ]"
  >
    <!-- Hover and click belong to the card face, not to the menu beside it. -->
    <div
      class="absolute inset-0 rounded-2xl overflow-hidden cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
      role="button"
      tabindex="0"
      :aria-label="`Edit ${npc.name || npc.id}`"
      @mouseenter="emit('hover', $event)"
      @mouseleave="emit('leave')"
      @click="open"
      @keydown.enter="open"
      @keydown.space.prevent="open"
    >
      <img v-if="npc.image_url" :src="imageUrl(npc.image_url)" class="absolute inset-0 w-full h-full object-cover group-hover:scale-110 transition-transform duration-700" />
      <div v-if="isGenerating" class="absolute inset-0 bg-slate-950/60 backdrop-blur-sm flex items-center justify-center z-20">
        <i class="ra ra-cycle animate-spin text-xl text-emerald-500"></i>
      </div>
      <div class="absolute top-2 left-2 right-11 flex flex-wrap items-center gap-1 z-10 pointer-events-none">
        <div
          v-if="isCompanion(npc)"
          :class="[tagClass, 'px-1.5 py-0.5 rounded-full font-black tracking-wide border border-sky-400/60 bg-sky-500/30 text-sky-100 pointer-events-auto']"
          :title="startsInParty(npc) ? 'Companion, in the party from the start' : 'Companion: can join the protagonist\'s party'"
        >{{ startsInParty(npc) ? 'IN PARTY' : 'COMPANION' }}</div>
        <div v-if="isPoolNpc(npc)" :class="[tagClass, 'px-1.5 py-0.5 rounded-full font-black tracking-wide border border-amber-500/50 bg-amber-500/30 text-amber-100 pointer-events-auto']" title="Only copies of this NPC appear">POOL</div>
        <div v-else-if="npc.is_hidden" :class="[tagClass, 'px-1.5 py-0.5 rounded-full font-black tracking-wide border border-violet-500/50 bg-violet-500/30 text-violet-200 pointer-events-auto']">HIDDEN</div>
        <div
          v-if="hasScript"
          class="p-0.5 rounded-full border border-purple-500/50 bg-purple-950/80 text-purple-300 shadow-md flex items-center justify-center backdrop-blur-sm pointer-events-auto shrink-0"
          title="Contains custom event script(s)"
        >
          <Brain class="w-3.5 h-3.5 text-purple-400" />
        </div>
      </div>
      <div class="absolute inset-0 bg-gradient-to-t from-slate-950 via-slate-950/20 to-transparent opacity-80"></div>
      <div class="absolute bottom-0 left-0 right-0 p-3">
        <!-- Name gets the full width (up to two lines); the type badge sits below it. -->
        <div :class="['text-white leading-tight line-clamp-2 break-words drop-shadow-md', NAME_CLASS[size]]" :title="npc.name">{{ npc.name }}</div>
        <span :class="[tagClass, 'inline-block mt-1 px-1.5 py-0.5 rounded font-black uppercase tracking-wider border border-indigo-400/30 bg-indigo-500/20 text-indigo-200']">{{ npc.npc_type || 'HUMANOID' }}</span>
        <div v-if="npc.role" :class="[tagClass, 'text-slate-300 font-bold uppercase tracking-tighter truncate opacity-70']">{{ npc.role }}</div>
        <!-- The cards are grouped by scene; only the catch-all group still names the NPC's scene. -->
        <div v-if="sceneLabel" :class="[tagClass, 'text-sky-400 font-bold uppercase tracking-tighter truncate opacity-90 mt-1 flex items-center gap-1']" :title="`Current Scene: ${npc.current_scene_id}`">
          <i class="ra ra-compass text-[10px]"></i>
          <span>{{ sceneLabel }}</span>
        </div>
        <div v-if="showStats && npc.stats" class="flex flex-wrap gap-1.5 mt-1.5">
          <template v-if="npc.stats.hp != null">
            <div :class="[tagClass, 'flex items-center gap-1 font-black text-red-500 bg-red-500/10 px-1 py-0.5 rounded border border-red-500/20']"><i class="ra ra-heart"></i> {{ npc.stats.hp }}</div>
          </template>
          <div :class="[tagClass, 'flex items-center gap-1 font-black px-1 py-0.5 rounded border', npc.is_killable === false ? 'text-amber-400 bg-amber-500/10 border-amber-500/20' : 'text-emerald-400 bg-emerald-500/10 border-emerald-500/20']">
            <i class="ra" :class="npc.is_killable === false ? 'ra-shield' : 'ra-crossed-swords'"></i>
            {{ npc.is_killable === false ? 'IMMORTAL' : 'KILLABLE' }}
          </div>
          <div :class="[tagClass, 'flex items-center gap-1 font-black px-1 py-0.5 rounded border', (npc.moveable || npc.movement_type === 'MOVABLE') ? 'text-sky-400 bg-sky-500/10 border-sky-500/20' : 'text-slate-400 bg-slate-800/40 border-slate-700/40']">
            <i class="ra" :class="(npc.moveable || npc.movement_type === 'MOVABLE') ? 'ra-footsteps' : 'ra-anchor'"></i>
            {{ (npc.moveable || npc.movement_type === 'MOVABLE') ? 'MOVEABLE' : 'STATIONARY' }}
          </div>
        </div>
        <div v-if="npc.inventory && npc.inventory.length > 0" class="flex flex-wrap gap-1 mt-2">
          <div v-for="item in npc.inventory.slice(0, 4)" :key="item.id" class="w-4 h-4 rounded-sm overflow-hidden border border-white/10 bg-black/40">
            <img v-if="item.image_url" :src="imageUrl(item.image_url)" class="w-full h-full object-cover" />
            <div v-else class="w-full h-full flex items-center justify-center">
              <i :class="['ra text-[8px]', getItemIcon(item.item_type), 'text-slate-500']"></i>
            </div>
          </div>
          <div v-if="npc.inventory.length > 4" :class="[tagClass, 'text-slate-500 font-bold self-center ml-0.5']">+{{ npc.inventory.length - 4 }}</div>
        </div>
      </div>
    </div>
    <div class="absolute top-2 right-2 z-40">
      <UiMenu :items="menu" :label="`Actions for ${npc.name || npc.id}`">
        <template #trigger="{ toggle, open }">
          <UiIconButton
            :icon="MoreVertical"
            :label="`Actions for ${npc.name || npc.id}`"
            variant="secondary"
            size="sm"
            :aria-expanded="open"
            aria-haspopup="menu"
            @click.stop="toggle"
          />
        </template>
      </UiMenu>
    </div>
  </div>
</template>
