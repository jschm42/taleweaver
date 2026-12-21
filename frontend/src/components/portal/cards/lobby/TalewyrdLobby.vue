<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Layers, LayoutGrid, UserRound, Swords } from 'lucide-vue-next'
import TalewyrdDuelScreen from '@/components/portal/cards/TalewyrdDuelScreen.vue'
import { useDuelArenas } from '@/composables/useDuelArenas'
import { rematchPayload, useDuelLobby, type DuelAiOptions } from '@/composables/useDuelLobby'
import { useDuelPreferences } from '@/composables/useDuelPreferences'
import { useToast } from '@/composables/useToast'
import { audioService } from '@/services/audioService'
import { cardsService } from '@/services/cardsService'
import { refreshConfig } from '@/store/config'
import type { DuelView } from '@/types/cards'
import DuelSessionsTab from './DuelSessionsTab.vue'
import DuelSetupTab from './DuelSetupTab.vue'

/** The Talewyrd page of the portal. A running duel opens on top of it. */
const props = defineProps<{
  /** An own deck to preselect, e.g. one just installed from the library. */
  deckId?: string
}>()

type LobbyTab = 'setup' | 'sessions'

const router = useRouter()
const toast = useToast()
const lobby = useDuelLobby()
const preferences = useDuelPreferences()
const arenas = useDuelArenas(preferences)
const { loading, loaded, duels, characters } = lobby

const tab = ref<LobbyTab>('setup')
const busy = ref(false)
const activeDuel = ref<DuelView | null>(null)

const tabs = computed<{ id: LobbyTab; label: string; count: number }[]>(() => [
  { id: 'setup', label: 'New duel', count: 0 },
  { id: 'sessions', label: 'My duels', count: duels.value?.active_duels.length ?? 0 },
])

/** Falls back to the default set when nothing is stored or a stored die no longer exists. */
function keepKnownDice(): void {
  if (!duels.value) return
  const { dice } = preferences
  const known = new Set(duels.value.dice_presets.map((die) => die.id))
  const usable =
    dice.value.length >= 3 && dice.value.length <= 5 && dice.value.every((id) => known.has(id))
  if (!usable) dice.value = [...duels.value.dice_sets[0].dice]
}

async function loadLobby(): Promise<void> {
  await Promise.all([lobby.load(), arenas.load()])
  keepKnownDice()
  lobby.preselectDeck(props.deckId)
}

async function openDuel(request: () => Promise<DuelView>, failure: string): Promise<void> {
  if (preferences.autoTts.value) audioService.unlock()
  busy.value = true
  try {
    activeDuel.value = await request()
    if (activeDuel.value.fighter_remarks_failed) {
      toast.info('The fighter remarks could not be written. The duel starts without them.')
    }
    if (activeDuel.value.in_character_failed) {
      toast.info('The character could not be read. The opponent plays by its play style only.')
    }
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : failure)
  } finally {
    busy.value = false
  }
}

function aiOptions(): DuelAiOptions {
  return {
    fighterRemarks: preferences.fighterRemarks.value,
    inCharacter: preferences.inCharacter.value,
  }
}

function startDuel(): Promise<void> {
  const payload = {
    ...lobby.payload(preferences.dice.value, aiOptions()),
    arena_id: arenas.chosen.value?.id ?? null,
  }
  return openDuel(() => cardsService.createDuel(payload), 'Could not start the duel.')
}

function rematch(): Promise<void> {
  if (!activeDuel.value) return Promise.resolve()
  const payload = rematchPayload(
    activeDuel.value,
    preferences.dice.value,
    aiOptions(),
  )
  return openDuel(() => cardsService.createDuel(payload), 'Could not start the rematch.')
}

function resumeDuel(id: string): Promise<void> {
  return openDuel(() => cardsService.getDuel(id), 'Could not resume the duel.')
}

function leaveDuel(): void {
  if (activeDuel.value?.match.phase !== 'finished') tab.value = 'sessions'
  activeDuel.value = null
  void lobby.load()
}

onMounted(() => {
  void refreshConfig()
  void loadLobby()
})
watch(() => props.deckId, lobby.preselectDeck)
</script>

<template>
  <div class="mx-auto w-full max-w-6xl space-y-5">
    <header class="flex flex-wrap items-center gap-3">
      <div class="min-w-64 flex-1">
        <h2 class="font-fantasy text-2xl font-bold text-white sm:text-3xl">Talewyrd</h2>
        <p class="text-sm text-slate-400">
          Duel your characters with cards and dice. Experimental: rules may change and duels may be reset.
        </p>
      </div>
      <button
        type="button"
        class="inline-flex items-center gap-2 rounded-xl border border-white/15 px-4 py-2 text-sm font-semibold text-slate-200 hover:bg-white/10"
        @click="router.push({ name: 'cards' })"
      >
        <LayoutGrid class="h-4 w-4" aria-hidden="true" /> My cards
      </button>
      <button
        type="button"
        class="inline-flex items-center gap-2 rounded-xl border border-white/15 px-4 py-2 text-sm font-semibold text-slate-200 hover:bg-white/10"
        @click="router.push({ name: 'decks' })"
      >
        <Layers class="h-4 w-4" aria-hidden="true" /> My decks
      </button>
      <button
        type="button"
        class="inline-flex items-center gap-2 rounded-xl border border-white/15 px-4 py-2 text-sm font-semibold text-slate-200 hover:bg-white/10"
        @click="router.push({ name: 'arenas' })"
      >
        <Swords class="h-4 w-4" aria-hidden="true" /> My arenas
      </button>
    </header>

    <div class="flex gap-1 rounded-2xl border border-white/10 bg-white/[0.03] p-1" role="tablist" aria-label="Talewyrd">
      <button
        v-for="entry in tabs"
        :key="entry.id"
        type="button"
        role="tab"
        :aria-selected="tab === entry.id"
        class="flex flex-1 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-bold transition"
        :class="tab === entry.id ? 'bg-aether-primary/15 text-aether-primary' : 'text-slate-400 hover:text-white'"
        @click="tab = entry.id"
      >
        {{ entry.label }}
        <span v-if="entry.count" class="rounded-full bg-amber-400 px-2 text-xs font-bold text-slate-950">
          {{ entry.count }}
        </span>
      </button>
    </div>

    <p v-if="!loaded && loading" class="py-24 text-center text-sm text-slate-400">Loading Talewyrd...</p>

    <div v-else-if="!loaded" class="space-y-4 py-24 text-center">
      <p class="text-sm text-slate-300">Talewyrd could not be loaded.</p>
      <button
        type="button"
        class="rounded-xl bg-amber-400 px-4 py-2 text-sm font-bold text-slate-950 hover:bg-amber-300"
        @click="loadLobby"
      >
        Try again
      </button>
    </div>

    <DuelSessionsTab
      v-else-if="tab === 'sessions' && duels"
      :duels="duels"
      :busy="busy"
      @resume="resumeDuel"
      @changed="lobby.load"
      @create="tab = 'setup'"
    />

    <div
      v-else-if="!characters.length"
      class="space-y-3 rounded-3xl border border-white/10 bg-slate-900/70 p-12 text-center"
    >
      <UserRound class="mx-auto h-12 w-12 text-slate-500" aria-hidden="true" />
      <h3 class="font-fantasy text-xl font-bold text-white">Create a character first</h3>
      <p class="mx-auto max-w-md text-sm text-slate-400">
        You and your opponent are characters from &ldquo;My characters&rdquo;. Their portraits and profiles give
        each duel its faces and personality.
      </p>
      <button
        type="button"
        class="rounded-xl bg-amber-400 px-5 py-2.5 text-sm font-bold text-slate-950 hover:bg-amber-300"
        @click="router.push({ name: 'characters' })"
      >
        Open My characters
      </button>
    </div>

    <DuelSetupTab
      v-else
      :lobby="lobby"
      :arenas="arenas"
      :preferences="preferences"
      :busy="busy"
      @start="startDuel"
    />

    <TalewyrdDuelScreen
      v-if="activeDuel"
      v-model:duel="activeDuel"
      :preferences="preferences"
      :starting="busy"
      @rematch="rematch"
      @leave="leaveDuel"
    />
  </div>
</template>
