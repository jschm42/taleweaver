<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Layers, LayoutGrid, Play, RotateCcw, Sparkles, Trophy, UserRound, X } from 'lucide-vue-next'
import type {
  AiSkill,
  AiStyle,
  DuelAction,
  DuelListResponse,
  DuelView,
  RulesVariant,
  UserDeckRecord,
} from '@/types/cards'
import type { LibraryCharacter } from '@/types/heroes'
import { cardsService } from '@/services/cardsService'
import { characterLibraryService } from '@/services/characterLibraryService'
import { useToast } from '@/composables/useToast'
import CardDuelBoard from '@/components/portal/cards/CardDuelBoard.vue'

const props = defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
}>()

const router = useRouter()
const toast = useToast()

const loading = ref(false)
const busy = ref(false)
const activeDuel = ref<DuelView | null>(null)
const duelsData = ref<DuelListResponse | null>(null)
const userDecks = ref<UserDeckRecord[]>([])
const starterDecks = ref<UserDeckRecord[]>([])
const characters = ref<LibraryCharacter[]>([])

const variant = ref<RulesVariant>('quick')
const playerDeckId = ref('')
const opponentCharacterId = ref('')
const opponentDeckMode = ref<'favorite' | 'deck' | 'starter' | 'random'>('random')
const opponentDeckId = ref('')
const saveFavoriteDeck = ref(false)
const skill = ref<AiSkill>('adept')
const style = ref<AiStyle>('aggressive')

const allValidDecks = computed(() =>
  [...userDecks.value.filter((d) => d.validation.valid), ...starterDecks.value].filter(
    (d) => d.variant === variant.value,
  ),
)

const selectedCharacter = computed(
  () => characters.value.find((c) => c.id === opponentCharacterId.value) ?? null,
)

const opponentStats = computed(() => {
  if (!opponentCharacterId.value || !duelsData.value) return null
  return duelsData.value.stats.by_opponent[opponentCharacterId.value] || null
})

watch(variant, () => {
  const first = allValidDecks.value[0]
  if (first && !allValidDecks.value.some((d) => d.id === playerDeckId.value)) {
    playerDeckId.value = first.id
  }
  if (first && !allValidDecks.value.some((d) => d.id === opponentDeckId.value)) {
    opponentDeckId.value = first.id
  }
})

watch(opponentCharacterId, () => {
  const fav = selectedCharacter.value?.favorite_deck_id
  if (fav && allValidDecks.value.some((d) => d.id === fav)) {
    opponentDeckMode.value = 'favorite'
    opponentDeckId.value = fav
  } else if (opponentDeckMode.value === 'favorite') {
    opponentDeckMode.value = 'random'
  }
})

async function loadLobby(): Promise<void> {
  loading.value = true
  try {
    const [duelsRes, decksRes, charList] = await Promise.all([
      cardsService.listDuels(),
      cardsService.listDecks(),
      characterLibraryService.list(),
    ])
    duelsData.value = duelsRes
    userDecks.value = decksRes.decks
    starterDecks.value = decksRes.starter_decks
    characters.value = charList
    if (!playerDeckId.value && allValidDecks.value[0]) {
      playerDeckId.value = allValidDecks.value[0].id
    }
    if (!opponentDeckId.value && allValidDecks.value[0]) {
      opponentDeckId.value = allValidDecks.value[0].id
    }
    if (!opponentCharacterId.value && characters.value[0]) {
      opponentCharacterId.value = characters.value[0].id
    }
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to load Talewyrd lobby.')
  } finally {
    loading.value = false
  }
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      activeDuel.value = null
      void loadLobby()
    }
  },
)

async function startDuel(): Promise<void> {
  if (!playerDeckId.value || !opponentCharacterId.value) return
  busy.value = true
  try {
    const mode = opponentDeckMode.value
    const resolvedOppDeck =
      mode === 'random'
        ? null
        : mode === 'favorite'
          ? selectedCharacter.value?.favorite_deck_id || opponentDeckId.value
          : opponentDeckId.value
    const duel = await cardsService.createDuel({
      player_deck_id: playerDeckId.value,
      opponent_character_id: opponentCharacterId.value,
      opponent_deck_mode: mode,
      opponent_deck_id: resolvedOppDeck,
      save_favorite_deck: saveFavoriteDeck.value && mode !== 'random',
      skill: skill.value,
      style: style.value,
      variant: variant.value,
    })
    activeDuel.value = duel
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Could not start duel.')
  } finally {
    busy.value = false
  }
}

async function resumeDuel(id: string): Promise<void> {
  busy.value = true
  try {
    activeDuel.value = await cardsService.getDuel(id)
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Could not resume duel.')
  } finally {
    busy.value = false
  }
}

async function handleAction(action: DuelAction): Promise<void> {
  if (!activeDuel.value) return
  busy.value = true
  try {
    activeDuel.value = await cardsService.sendAction(activeDuel.value.id, action)
    if (activeDuel.value.match.phase === 'finished') {
      void loadLobby()
    }
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Move failed.')
  } finally {
    busy.value = false
  }
}

async function handleRemark(message: string): Promise<void> {
  if (!activeDuel.value) return
  busy.value = true
  try {
    activeDuel.value = await cardsService.sendRemark(activeDuel.value.id, message)
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Could not send remark.')
  } finally {
    busy.value = false
  }
}

function go(name: 'cards' | 'decks' | 'characters'): void {
  emit('close')
  void router.push({ name })
}
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="fixed inset-0 z-[180] flex items-center justify-center bg-slate-950/85 backdrop-blur-sm p-2 sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Talewyrd Portal Duel"
    >
      <div class="w-full max-w-7xl max-h-[95vh] rounded-2xl border border-amber-300/20 bg-[#08101e] text-slate-100 shadow-2xl flex flex-col overflow-hidden">
        <!-- Header -->
        <div class="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-white/10 bg-slate-950/60">
          <div class="flex items-center gap-2.5">
            <Sparkles class="w-5 h-5 text-amber-300" />
            <h2 class="font-fantasy text-lg font-bold text-white">Talewyrd</h2>
            <span class="rounded-md bg-amber-500/20 border border-amber-300/40 px-2 py-0.5 text-[11px] font-bold text-amber-200">
              Experimental
            </span>
          </div>
          <div class="flex flex-wrap items-center gap-2">
            <button
              type="button"
              class="inline-flex items-center gap-1.5 rounded-md border border-white/15 bg-white/5 px-2.5 py-1.5 text-xs font-semibold text-slate-200 hover:bg-white/10"
              @click="go('cards')"
            >
              <LayoutGrid class="w-3.5 h-3.5" /> My cards
            </button>
            <button
              type="button"
              class="inline-flex items-center gap-1.5 rounded-md border border-white/15 bg-white/5 px-2.5 py-1.5 text-xs font-semibold text-slate-200 hover:bg-white/10"
              @click="go('decks')"
            >
              <Layers class="w-3.5 h-3.5" /> My decks
            </button>
            <button
              type="button"
              class="w-8 h-8 rounded-md border border-white/10 bg-white/5 flex items-center justify-center text-slate-300 hover:text-white hover:bg-white/10"
              aria-label="Close Talewyrd"
              @click="emit('close')"
            >
              <X class="w-4 h-4" />
            </button>
          </div>
        </div>

        <!-- Body -->
        <div class="flex-1 overflow-y-auto p-4 flex flex-col gap-4">
          <template v-if="activeDuel">
            <!-- Post-match banner -->
            <div
              v-if="activeDuel.match.phase === 'finished'"
              class="rounded-xl border p-4 flex flex-wrap items-center justify-between gap-3"
              :class="activeDuel.match.winner === 'player' ? 'border-emerald-400/50 bg-emerald-500/15' : 'border-rose-400/50 bg-rose-500/15'"
            >
              <div class="flex items-center gap-2.5">
                <Trophy class="w-6 h-6 text-amber-300" />
                <div>
                  <div class="font-fantasy text-lg font-bold text-white">
                    {{ activeDuel.match.winner === 'player' ? 'Victory!' : 'Defeat' }}
                  </div>
                  <div class="text-xs text-slate-200">
                    Finished in {{ activeDuel.turns_played }} rounds against {{ activeDuel.opponent_name }}.
                  </div>
                </div>
              </div>
              <div class="flex gap-2">
                <button
                  type="button"
                  class="inline-flex items-center gap-1.5 rounded-md bg-amber-500 px-3 py-1.5 text-xs font-bold text-slate-950 hover:bg-amber-400"
                  :disabled="busy"
                  @click="startDuel"
                >
                  <RotateCcw class="w-3.5 h-3.5" /> Rematch
                </button>
                <button
                  type="button"
                  class="rounded-md border border-white/20 bg-white/10 px-3 py-1.5 text-xs font-semibold text-white hover:bg-white/20"
                  @click="activeDuel = null"
                >
                  Back to lobby
                </button>
              </div>
            </div>

            <CardDuelBoard
              :duel="activeDuel"
              :busy="busy"
              @action="handleAction"
              @remark="handleRemark"
            />
          </template>

          <template v-else>
            <div class="rounded-lg border border-amber-300/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-100">
              Experimental preview: rules, cards, and deck formats may still change, and saved decks
              or duels may be reset.
            </div>

            <div v-if="loading" class="text-center py-12 text-sm text-slate-400">
              Loading Talewyrd lobby...
            </div>

            <template v-else>
              <!-- Resume active duels -->
              <div v-if="duelsData?.active_duels.length" class="space-y-2">
                <div class="text-xs font-bold uppercase text-slate-400">Resume active duel</div>
                <div class="grid grid-cols-1 md:grid-cols-2 gap-2">
                  <button
                    v-for="d in duelsData.active_duels"
                    :key="d.id"
                    type="button"
                    class="rounded-xl border border-amber-300/30 bg-amber-500/10 p-3 flex items-center justify-between hover:bg-amber-500/15 text-left"
                    @click="resumeDuel(d.id)"
                  >
                    <div>
                      <div class="text-sm font-bold text-white">vs {{ d.opponent_name }}</div>
                      <div class="text-xs text-slate-300">
                        {{ d.player_deck_name }} &middot; Round {{ d.turns_played }} &middot; {{ d.variant }}
                      </div>
                    </div>
                    <Play class="w-4 h-4 text-amber-300 shrink-0" />
                  </button>
                </div>
              </div>

              <div v-if="characters.length === 0" class="rounded-xl border border-white/10 bg-slate-900/70 p-8 text-center space-y-3">
                <UserRound class="w-8 h-8 text-slate-400 mx-auto" />
                <div class="text-sm font-bold text-white">Create an opponent character first</div>
                <p class="text-xs text-slate-400 max-w-md mx-auto">
                  Portal duels pit you against characters from &ldquo;My characters&rdquo;. Their
                  portrait and profile give your opponent a face and personality.
                </p>
                <button
                  type="button"
                  class="rounded-md bg-amber-500 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-amber-400"
                  @click="go('characters')"
                >
                  Open My characters
                </button>
              </div>

              <div v-else class="grid grid-cols-1 lg:grid-cols-12 gap-4">
                <div class="lg:col-span-8 rounded-xl border border-white/10 bg-slate-900/70 p-4 space-y-4">
                  <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <label class="space-y-1 text-xs">
                      <span class="font-semibold text-slate-300">Match variant</span>
                      <select
                        v-model="variant"
                        class="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                      >
                        <option value="quick">Quick match (15 cards, 12 Vitality)</option>
                        <option value="standard">Standard (30 cards, 20 Vitality)</option>
                      </select>
                    </label>
                    <label class="space-y-1 text-xs">
                      <span class="font-semibold text-slate-300">Your deck</span>
                      <select
                        v-model="playerDeckId"
                        class="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                      >
                        <option v-for="deck in allValidDecks" :key="deck.id" :value="deck.id">
                          {{ deck.name }}{{ deck.is_starter ? ' (Starter)' : '' }}
                        </option>
                      </select>
                    </label>
                    <label class="space-y-1 text-xs">
                      <span class="font-semibold text-slate-300">Opponent (My characters)</span>
                      <select
                        v-model="opponentCharacterId"
                        class="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                      >
                        <option v-for="c in characters" :key="c.id" :value="c.id">
                          {{ c.sheet.name || 'Unnamed' }}
                        </option>
                      </select>
                    </label>
                    <label class="space-y-1 text-xs">
                      <span class="font-semibold text-slate-300">Opponent deck mode</span>
                      <select
                        v-model="opponentDeckMode"
                        class="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                      >
                        <option v-if="selectedCharacter?.favorite_deck_id" value="favorite">
                          Character&rsquo;s favourite deck
                        </option>
                        <option value="random">Random fitting starter</option>
                        <option value="starter">Choose starter deck</option>
                        <option value="deck">Choose one of my decks</option>
                      </select>
                    </label>
                  </div>

                  <div v-if="opponentDeckMode === 'starter' || opponentDeckMode === 'deck'" class="space-y-2">
                    <label class="space-y-1 text-xs block">
                      <span class="font-semibold text-slate-300">Opponent deck</span>
                      <select
                        v-model="opponentDeckId"
                        class="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                      >
                        <option
                          v-for="deck in allValidDecks.filter((d) => opponentDeckMode === 'starter' ? d.is_starter : !d.is_starter)"
                          :key="deck.id"
                          :value="deck.id"
                        >
                          {{ deck.name }}
                        </option>
                      </select>
                    </label>
                    <label class="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                      <input v-model="saveFavoriteDeck" type="checkbox" />
                      Save as {{ selectedCharacter?.sheet.name || 'opponent' }}&rsquo;s favourite deck
                    </label>
                  </div>

                  <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <label class="space-y-1 text-xs">
                      <span class="font-semibold text-slate-300">AI skill</span>
                      <select
                        v-model="skill"
                        class="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                      >
                        <option value="novice">Novice</option>
                        <option value="adept">Adept</option>
                        <option value="master">Master</option>
                      </select>
                    </label>
                    <label class="space-y-1 text-xs">
                      <span class="font-semibold text-slate-300">Play style</span>
                      <select
                        v-model="style"
                        class="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                      >
                        <option value="aggressive">Aggressive</option>
                        <option value="cautious">Cautious</option>
                        <option value="playful">Playful</option>
                      </select>
                    </label>
                  </div>

                  <div class="flex items-center justify-between pt-2">
                    <div class="text-xs text-slate-400">
                      <span v-if="opponentStats">
                        Record vs {{ selectedCharacter?.sheet.name }}:
                        <strong class="text-emerald-300">{{ opponentStats.wins }}W</strong> /
                        <strong class="text-rose-300">{{ opponentStats.losses }}L</strong>
                      </span>
                    </div>
                    <button
                      type="button"
                      class="inline-flex items-center gap-2 rounded-md bg-amber-500 px-5 py-2.5 text-sm font-bold text-slate-950 hover:bg-amber-400 disabled:opacity-40"
                      :disabled="busy || !playerDeckId || !opponentCharacterId"
                      @click="startDuel"
                    >
                      <Play class="w-4 h-4" /> Start duel
                    </button>
                  </div>
                </div>

                <!-- Stats sidebar -->
                <div class="lg:col-span-4 rounded-xl border border-white/10 bg-slate-900/70 p-4 space-y-3">
                  <div class="text-xs font-bold uppercase text-slate-400">Portal record</div>
                  <div class="grid grid-cols-2 gap-2 text-center">
                    <div class="rounded-lg bg-emerald-500/10 border border-emerald-400/20 p-3">
                      <div class="text-2xl font-bold text-emerald-300">
                        {{ duelsData?.stats.total_wins || 0 }}
                      </div>
                      <div class="text-xs text-slate-400">Wins</div>
                    </div>
                    <div class="rounded-lg bg-rose-500/10 border border-rose-400/20 p-3">
                      <div class="text-2xl font-bold text-rose-300">
                        {{ duelsData?.stats.total_losses || 0 }}
                      </div>
                      <div class="text-xs text-slate-400">Losses</div>
                    </div>
                  </div>
                  <div v-if="duelsData?.recent_duels.length" class="space-y-1.5 pt-2">
                    <div class="text-xs font-semibold text-slate-400">Recent duels</div>
                    <div
                      v-for="r in duelsData.recent_duels.slice(0, 6)"
                      :key="r.id"
                      class="flex items-center justify-between text-xs rounded-md bg-white/5 px-2.5 py-1.5"
                    >
                      <span class="truncate text-slate-200">vs {{ r.opponent_name }}</span>
                      <span
                        class="font-bold uppercase shrink-0 ml-2"
                        :class="r.status === 'won' ? 'text-emerald-300' : 'text-rose-300'"
                      >
                        {{ r.status }}
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            </template>
          </template>
        </div>
      </div>
    </div>
  </Teleport>
</template>
