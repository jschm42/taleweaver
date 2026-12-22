<script setup lang="ts">
import { Play, Swords, Trash2, UserRound } from 'lucide-vue-next'
import { useConfirm } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import { cardsService } from '@/services/cardsService'
import type { DuelListResponse, DuelSummary } from '@/types/cards'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'

/** Running duels to go on with, the record and the finished duels. */
defineProps<{ duels: DuelListResponse; busy: boolean }>()
const emit = defineEmits<{ resume: [id: string]; changed: []; create: [] }>()

const confirm = useConfirm()
const toast = useToast()

function portraits(duel: DuelSummary): (string | null)[] {
  return [duel.player_portrait, duel.opponent_portrait].map((url) =>
    url && hasRenderableImagePath(url) ? getImageUrl(url) : null,
  )
}

function finishedOn(duel: DuelSummary): string {
  return duel.finished_at ? new Date(duel.finished_at).toLocaleDateString() : ''
}

async function remove(duel: DuelSummary): Promise<void> {
  const counted = duel.status !== 'active'
  const agreed = await confirm({
    title: 'Delete this duel?',
    message: `The duel against ${duel.opponent_name} is removed${counted ? ' and no longer counts in your record' : ''}.`,
    confirmLabel: 'Delete duel',
    danger: true,
  })
  if (!agreed) return
  try {
    await cardsService.deleteDuel(duel.id)
    emit('changed')
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Could not delete the duel.')
  }
}
</script>

<template>
  <div class="space-y-8">
    <section class="space-y-3">
      <h3 class="font-fantasy text-lg font-bold text-white">Running duels</h3>
      <div v-if="!duels.active_duels.length" class="rounded-2xl border border-dashed border-white/15 py-10 text-center">
        <Swords class="mx-auto h-8 w-8 text-slate-600" aria-hidden="true" />
        <p class="mt-3 text-sm text-slate-400">No duel is waiting for your move.</p>
        <button
          type="button"
          class="mt-4 rounded-xl bg-amber-400 px-4 py-2 text-sm font-bold text-slate-950 hover:bg-amber-300"
          @click="emit('create')"
        >
          Set up a duel
        </button>
      </div>
      <ul v-else class="grid gap-3 xl:grid-cols-2">
        <li
          v-for="duel in duels.active_duels"
          :key="duel.id"
          class="flex items-center gap-3 rounded-2xl border border-white/10 bg-slate-900/70 p-3"
        >
          <div class="hidden shrink-0 -space-x-4 sm:flex">
            <span
              v-for="(url, index) in portraits(duel)"
              :key="index"
              class="flex h-16 w-16 items-center justify-center overflow-hidden rounded-full border-2 bg-slate-950 text-slate-500"
              :class="index === 0 ? 'border-emerald-400/60' : 'border-rose-400/60'"
            >
              <img v-if="url" :src="url" alt="" class="h-full w-full object-cover object-top" />
              <UserRound v-else class="h-7 w-7" aria-hidden="true" />
            </span>
          </div>
          <div class="min-w-0 flex-1">
            <div class="line-clamp-2 text-sm font-bold text-white">{{ duel.player_name }} vs {{ duel.opponent_name }}</div>
            <div class="truncate text-xs text-slate-400">{{ duel.player_deck_name }}</div>
            <div class="text-xs text-slate-400">
              Round {{ duel.turns_played }}, {{ duel.variant === 'quick' ? 'quick' : 'standard' }} match
            </div>
          </div>
          <button
            type="button"
            class="rounded-lg p-2 text-slate-400 hover:bg-white/10 hover:text-rose-300"
            :aria-label="`Delete the duel against ${duel.opponent_name}`"
            @click="remove(duel)"
          >
            <Trash2 class="h-4 w-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            class="inline-flex items-center gap-1.5 rounded-xl bg-amber-400 px-4 py-2 text-sm font-bold text-slate-950 hover:bg-amber-300 disabled:opacity-50"
            :disabled="busy"
            @click="emit('resume', duel.id)"
          >
            <Play class="h-4 w-4" aria-hidden="true" /> Resume
          </button>
        </li>
      </ul>
    </section>

    <section class="space-y-3">
      <div class="flex flex-wrap items-baseline justify-between gap-2">
        <h3 class="font-fantasy text-lg font-bold text-white">Finished duels</h3>
        <p class="text-sm text-slate-300">
          <strong class="text-emerald-300">{{ duels.stats.total_wins }}</strong> won,
          <strong class="text-rose-300">{{ duels.stats.total_losses }}</strong> lost
        </p>
      </div>
      <p v-if="!duels.recent_duels.length" class="text-sm text-slate-400">You have not finished a duel yet.</p>
      <ul v-else class="divide-y divide-white/5 overflow-hidden rounded-2xl border border-white/10 bg-slate-900/70">
        <li v-for="duel in duels.recent_duels" :key="duel.id" class="flex items-center gap-3 px-4 py-2.5 text-sm">
          <span class="w-10 shrink-0 text-xs font-bold" :class="duel.status === 'won' ? 'text-emerald-300' : 'text-rose-300'">
            {{ duel.status === 'won' ? 'Won' : 'Lost' }}
          </span>
          <span class="min-w-0 flex-1 truncate text-slate-200">
            vs {{ duel.opponent_name }}
            <span class="text-slate-400">with {{ duel.player_deck_name }}</span>
          </span>
          <span class="hidden shrink-0 text-xs text-slate-400 sm:inline">{{ duel.turns_played }} rounds</span>
          <span class="shrink-0 text-xs text-slate-400">{{ finishedOn(duel) }}</span>
          <button
            type="button"
            class="shrink-0 rounded-lg p-1.5 text-slate-400 hover:bg-white/10 hover:text-rose-300"
            :aria-label="`Delete the duel against ${duel.opponent_name}`"
            @click="remove(duel)"
          >
            <Trash2 class="h-4 w-4" aria-hidden="true" />
          </button>
        </li>
      </ul>
    </section>
  </div>
</template>
