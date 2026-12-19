<script setup lang="ts">
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { Flame, Flag, Info, RotateCcw, Trophy } from 'lucide-vue-next'
import type {
  CardDefinition,
  DuelAction,
  DuelSide,
  DuelView,
  FighterInstance,
  RolledDie,
} from '@/types/cards'
import { useConfirm } from '@/composables/useDialogs'
import { useDuelSacrifice } from '@/composables/useDuelSacrifice'
import { innerRarityFrame, RARITY_HAND_BORDER } from '@/utils/duelCardFrame'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'
import { canAttackOnPath, type SacrificeOffer } from '@/utils/duelActions'
import { attackDieBonus, diceFromLog } from '@/utils/duelDice'
import DuelChronicle from './DuelChronicle.vue'
import DuelCardDetailModal from './DuelCardDetailModal.vue'
import DuelCardHoverPreview from './DuelCardHoverPreview.vue'
import DuelDieFace from './DuelDieFace.vue'
import DuelOpponentDice from './DuelOpponentDice.vue'
import DuelSacrificeBar from './DuelSacrificeBar.vue'
import type { TalewyrdFighterData } from './arena/types'

const TalewyrdArena = defineAsyncComponent(() => import('./arena/TalewyrdArena.vue'))

const DIE_USE_EMBER = 1
const LOW_VITALITY_RATIO = 0.25
const CHRONICLE_STORAGE_KEY = 'tw_card_duel_chronicle_collapsed'

const HOVER_PREVIEW_WIDTH = 232
const HOVER_PREVIEW_GAP = 10

const props = defineProps<{
  duel: DuelView
  busy: boolean
  fast?: boolean
  autoTts?: boolean
  fighterTts?: boolean
  reducedMotion?: boolean
}>()

const emit = defineEmits<{
  (e: 'action', action: DuelAction): void
  (e: 'remark', message: string): void
  (e: 'rematch'): void
  (e: 'back'): void
  (e: 'playing', isPlaying: boolean): void
}>()

const confirm = useConfirm()

const arenaPlaying = ref(false)
const revealedCount = ref(0)
const selectedHandIndex = ref<number | null>(null)
const selectedDieIndex = ref<number | null>(null)
const starChoice = ref<number>(6)
const chronicleCollapsed = ref(readChronicleCollapsed())
const hoverInfo = ref<{ fighter: TalewyrdFighterData; x: number; y: number } | null>(null)
const handHover = ref<{ card: CardDefinition; left: number; bottom: number } | null>(null)
const inspected = ref<{ card: CardDefinition; fighter: FighterInstance | null } | null>(null)

const match = computed(() => props.duel.match)
const sacrifice = useDuelSacrifice(() => props.duel)
const { offers: sacrificeOfferList, active: activeSacrifice, picked: sacrificedDice } = sacrifice
const isFinished = computed(() => match.value.phase === 'finished')
const outcomeShown = computed(() => isFinished.value && !arenaPlaying.value)
const isMyTurn = computed(() => !isFinished.value && match.value.active_side === 'player')
const locked = computed(() => props.busy || arenaPlaying.value || !isMyTurn.value)

const lowHealth = computed(() => {
  if (arenaPlaying.value || isFinished.value) return false
  const max = Math.max(1, match.value.you.max_vitality)
  return match.value.you.vitality > 0 && match.value.you.vitality / max <= LOW_VITALITY_RATIO
})

const selectedHandCard = computed<CardDefinition | null>(() => {
  if (selectedHandIndex.value === null) return null
  return match.value.you.hand[selectedHandIndex.value] ?? null
})

/** What the selected die adds to an attack, before the fighter's own bonuses. */
const selectedDieDamage = computed(() => {
  const die = selectedDie.value
  if (!die) return 0
  return attackDieBonus(die.is_star ? starChoice.value : (die.resolved_value ?? Number(die.raw_value)), [])
})

const selectedDie = computed<RolledDie | null>(() => {
  if (selectedDieIndex.value === null) return null
  return match.value.you.rolled_dice[selectedDieIndex.value] ?? null
})

const canReroll = computed(
  () =>
    !locked.value &&
    selectedDie.value !== null &&
    !selectedDie.value.assigned_to &&
    match.value.you.ember >= 1 &&
    (!match.value.you.reroll_used || match.value.you.extra_rerolls > 0),
)

const starValueOptions = computed(() => {
  const sides = selectedDie.value?.sides || 6
  return Array.from({ length: sides }, (_, idx) => idx + 1)
})

const canPayDie = computed(() => match.value.you.ember >= DIE_USE_EMBER)

const visibleLogs = computed(() => match.value.log.slice(0, revealedCount.value))
// From the revealed events, so the dice change in step with the animations.
const opponentDice = computed(() => diceFromLog(visibleLogs.value, 'opponent'))

const eligibleAbilityActions = computed(() => {
  if (!selectedDie.value || selectedDieIndex.value === null) return []
  const items: Array<{ fighter: FighterInstance; abilityIndex: number; label: string }> = []
  for (const fighter of match.value.you.paths) {
    if (!fighter) continue
    const def = match.value.card_catalog[fighter.card_id]
    if (!def) continue
    def.abilities.forEach((ab, abilityIndex) => {
      if (ab.trigger !== 'ON_DIE_ASSIGNED') return
      const req = ab.die_min ? `${ab.die_min}+` : ab.die_exact ? `=${ab.die_exact}` : 'any'
      items.push({
        fighter,
        abilityIndex,
        label: `${fighter.name} (${req} → ${ab.effect.toLowerCase()} ${ab.amount})`,
      })
    })
  }
  return items
})

const hoverCardDef = computed(() =>
  hoverInfo.value ? match.value.card_catalog[hoverInfo.value.fighter.cardId] ?? null : null,
)

// A played card leaves the hand without a pointerleave event.
watch(
  () => match.value.you.hand,
  () => {
    handHover.value = null
  },
)

function readChronicleCollapsed(): boolean {
  try {
    return window.localStorage.getItem(CHRONICLE_STORAGE_KEY) === '1'
  } catch {
    return false
  }
}

function toggleChronicle(): void {
  chronicleCollapsed.value = !chronicleCollapsed.value
  try {
    window.localStorage.setItem(CHRONICLE_STORAGE_KEY, chronicleCollapsed.value ? '1' : '0')
  } catch {
    // Ignore storage errors.
  }
}

function onPlaying(val: boolean): void {
  arenaPlaying.value = val
  emit('playing', val)
}

function cardArtUrl(raw: string | null | undefined): string | null {
  return raw && hasRenderableImagePath(raw) ? getImageUrl(raw) : null
}

function clearSelection(): void {
  sacrifice.cancel()
  selectedHandIndex.value = null
  selectedDieIndex.value = null
}

function selectHandCard(idx: number, card: CardDefinition): void {
  if (locked.value || card.cost > match.value.you.ember) return
  selectedDieIndex.value = null
  sacrifice.cancel()
  if (card.kind !== 'FIGHTER') {
    emit('action', { kind: 'play_card', hand_index: idx })
    clearSelection()
    return
  }
  selectedHandIndex.value = selectedHandIndex.value === idx ? null : idx
}

function selectDie(idx: number, die: RolledDie): void {
  if (locked.value || die.assigned_to) return
  if (activeSacrifice.value) {
    sacrifice.toggleDie(idx)
    return
  }
  selectedHandIndex.value = null
  if (selectedDieIndex.value === idx) {
    selectedDieIndex.value = null
    return
  }
  selectedDieIndex.value = idx
  starChoice.value = die.sides
}

function onArenaPathClick(side: DuelSide, pathIdx: number): void {
  if (side !== 'player' || locked.value) return
  const slot = match.value.you.paths[pathIdx]
  if (selectedHandCard.value?.kind === 'FIGHTER' && selectedHandIndex.value !== null && !slot) {
    emit('action', { kind: 'play_card', hand_index: selectedHandIndex.value, path: pathIdx })
    clearSelection()
    return
  }
  if (selectedDie.value && selectedDieIndex.value !== null && canAttackOnPath(props.duel.legal_actions, pathIdx)) {
    const action: DuelAction = {
      kind: 'assign_die_attack',
      die_index: selectedDieIndex.value,
      path: pathIdx,
    }
    if (selectedDie.value.is_star) action.star_value = starChoice.value
    emit('action', action)
    clearSelection()
  }
}

function onArenaHover(fighter: TalewyrdFighterData | null, event: MouseEvent | null): void {
  if (!fighter || !event) {
    hoverInfo.value = null
    return
  }
  hoverInfo.value = { fighter, x: event.clientX + 14, y: event.clientY - 12 }
}

function onHandEnter(card: CardDefinition, event: PointerEvent): void {
  if (event.pointerType === 'touch') return
  const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
  const centered = rect.left + rect.width / 2 - HOVER_PREVIEW_WIDTH / 2
  const maxLeft = window.innerWidth - HOVER_PREVIEW_WIDTH - HOVER_PREVIEW_GAP
  handHover.value = {
    card,
    left: Math.max(HOVER_PREVIEW_GAP, Math.min(centered, maxLeft)),
    bottom: window.innerHeight - rect.top + HOVER_PREVIEW_GAP,
  }
}

function inspectHandCard(card: CardDefinition): void {
  handHover.value = null
  inspected.value = { card, fighter: null }
}

function inspectFighter(fighterData: TalewyrdFighterData): void {
  const card = match.value.card_catalog[fighterData.cardId]
  if (!card) return
  const pool = fighterData.side === 'player' ? match.value.you.paths : match.value.opponent.paths
  const liveFighter = pool[fighterData.path] ?? null
  inspected.value = { card, fighter: liveFighter }
  hoverInfo.value = null
}

function triggerAbility(fighter: FighterInstance, abilityIndex: number): void {
  if (selectedDie.value === null || selectedDieIndex.value === null || locked.value) return
  const action: DuelAction = {
    kind: 'assign_die_ability',
    die_index: selectedDieIndex.value,
    fighter_uid: fighter.uid,
    ability_index: abilityIndex,
  }
  if (selectedDie.value.is_star) action.star_value = starChoice.value
  emit('action', action)
  clearSelection()
}

function startSacrifice(offer: SacrificeOffer): void {
  clearSelection()
  sacrifice.start(offer)
}

function confirmSacrifice(): void {
  const action = sacrifice.action()
  if (!action || locked.value) return
  emit('action', action)
  clearSelection()
}

function tradeDieForEmber(): void {
  if (selectedDieIndex.value === null || locked.value) return
  emit('action', { kind: 'trade_die_ember', die_index: selectedDieIndex.value })
  clearSelection()
}

function rerollDie(): void {
  if (selectedDieIndex.value === null || !canReroll.value) return
  emit('action', { kind: 'reroll_die', die_index: selectedDieIndex.value })
  clearSelection()
}

function endTurn(): void {
  if (locked.value) return
  clearSelection()
  emit('action', { kind: 'end_turn' })
}

async function concede(): Promise<void> {
  if (isFinished.value || props.busy) return
  const ok = await confirm({
    title: 'Concede duel',
    message: 'Forfeit this Talewyrd duel? It will count as a loss.',
    confirmLabel: 'Concede',
    danger: true,
  })
  if (ok) emit('action', { kind: 'concede' })
}
</script>

<template>
  <div
    class="relative flex-1 min-h-0 grid grid-cols-1 gap-3"
    :class="chronicleCollapsed ? 'md:grid-cols-[minmax(0,1fr)_44px]' : 'md:grid-cols-[minmax(0,1fr)_340px]'"
  >
    <!-- Left tabletop stage -->
    <div
      class="tw-combat-stage relative min-h-[500px] overflow-hidden flex flex-col"
      :class="{
        'is-victory': outcomeShown && match.winner === 'player',
        'is-defeat': outcomeShown && match.winner !== 'player',
        'is-low-health': lowHealth,
      }"
    >
      <div class="absolute inset-0 bg-gradient-to-b from-black/45 via-black/15 to-black/75" aria-hidden="true" />
      <div class="tw-combat-vignette absolute inset-0 pointer-events-none" aria-hidden="true" />

      <!-- PixiJS arena -->
      <div class="relative flex-1 min-h-[340px]">
        <TalewyrdArena
          :duel="duel"
          :summon-highlight="selectedHandCard?.kind === 'FIGHTER'"
          :selected-die="selectedDie"
          :fast="fast"
          :auto-tts="autoTts"
          :fighter-tts="fighterTts"
          :reduced-motion="reducedMotion"
          @path-click="onArenaPathClick"
          @revealed="revealedCount = $event"
          @playing="onPlaying"
          @hover="onArenaHover"
          @inspect="inspectFighter"
        >
          <template #opponent-dice>
            <DuelOpponentDice :name="duel.opponent_name" :dice="opponentDice" />
          </template>
        </TalewyrdArena>

        <!-- Helper hint -->
        <p
          v-if="selectedHandCard?.kind === 'FIGHTER'"
          class="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-max max-w-full rounded-full bg-slate-950/90 px-3 py-1 text-center text-xs font-semibold text-emerald-300 pointer-events-none"
        >
          Click a glowing empty path slot on your side to summon {{ selectedHandCard.name }}.
        </p>
        <p
          v-else-if="selectedDie"
          class="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-max max-w-full rounded-full bg-slate-950/90 px-3 py-1 text-center text-xs font-semibold text-amber-300 pointer-events-none"
        >
          {{
            canPayDie
              ? `Click a glowing fighter to attack with this die (+${selectedDieDamage} damage) for 1 Ember, or choose an action below.`
              : 'Using a die costs 1 Ember. Trade a die for Ember first.'
          }}
        </p>

        <!-- Post-match overlay -->
        <Transition name="tw-combat-outcome">
          <div
            v-if="outcomeShown"
            class="tw-combat-outcome"
            :class="match.winner === 'player' ? 'is-victory' : 'is-defeat'"
            role="status"
          >
            <Trophy class="w-8 h-8 text-amber-300 mx-auto mb-1" />
            <div class="tw-combat-outcome-title">
              {{ match.winner === 'player' ? 'Victory' : 'Defeat' }}
            </div>
            <p class="tw-combat-outcome-note">
              Finished in {{ duel.turns_played }} rounds against {{ duel.opponent_name }}.
            </p>
            <div class="flex flex-wrap items-center justify-center gap-2 pt-2">
              <button
                type="button"
                class="tw-dialog-button !px-6 !py-2"
                :disabled="busy"
                @click="emit('rematch')"
              >
                Rematch
              </button>
              <button
                type="button"
                class="rounded-md border border-white/25 bg-white/10 px-5 py-2 text-xs font-semibold text-white hover:bg-white/20"
                @click="emit('back')"
              >
                Back to lobby
              </button>
            </div>
          </div>
        </Transition>
      </div>

      <!-- Docked dice bar & controls -->
      <div class="relative shrink-0 border-t border-white/10 bg-slate-950/85 px-3 py-2 flex flex-wrap items-center justify-between gap-2">
        <DuelSacrificeBar
          :offers="isMyTurn ? sacrificeOfferList : []"
          :active="activeSacrifice"
          :picked-count="sacrificedDice.length"
          :locked="locked"
          @start="startSacrifice"
          @confirm="confirmSacrifice"
          @cancel="sacrifice.cancel()"
        />
        <div class="flex flex-wrap items-center gap-1.5">
          <button
            v-for="(die, idx) in match.you.rolled_dice"
            :key="`${die.die_id}-${idx}`"
            type="button"
            class="rounded-lg p-1 border transition-all flex items-center gap-1"
            :class="[
              die.assigned_to ? 'opacity-30 border-slate-800 cursor-default' : 'cursor-pointer',
              sacrificedDice.includes(idx)
                ? 'border-rose-400 bg-rose-500/30 scale-105'
                : selectedDieIndex === idx
                ? 'border-amber-400 bg-amber-500/20 scale-105'
                : 'border-slate-700 bg-slate-900 hover:border-amber-300/60',
            ]"
            :disabled="Boolean(die.assigned_to) || locked"
            @click="selectDie(idx, die)"
          >
            <DuelDieFace :die="die" />
          </button>

          <template v-if="selectedDie">
            <select
              v-if="selectedDie.is_star"
              v-model.number="starChoice"
              aria-label="Choose Star die value"
              class="rounded-md border border-amber-300/50 bg-slate-900 px-2 py-1 text-xs text-amber-200"
            >
              <option v-for="v in starValueOptions" :key="v" :value="v">Star = {{ v }}</option>
            </select>
            <button
              type="button"
              class="rounded-md border border-amber-400/40 bg-amber-500/15 px-2 py-1 text-xs font-semibold text-amber-200 hover:bg-amber-500/25"
              @click="tradeDieForEmber"
            >
              +1 Ember
            </button>
            <button
              type="button"
              class="inline-flex items-center gap-1 rounded-md border border-sky-400/40 bg-sky-500/15 px-2 py-1 text-xs font-semibold text-sky-200 hover:bg-sky-500/25 disabled:opacity-40"
              :disabled="!canReroll"
              @click="rerollDie"
            >
              <RotateCcw class="w-3.5 h-3.5" /> Reroll (1)
            </button>
            <button
              v-for="item in eligibleAbilityActions"
              :key="`${item.fighter.uid}-${item.abilityIndex}`"
              type="button"
              class="rounded-md border border-violet-400/45 bg-violet-500/15 px-2 py-1 text-xs font-semibold text-violet-200 hover:bg-violet-500/30 disabled:opacity-40"
              :disabled="!canPayDie"
              @click="triggerAbility(item.fighter, item.abilityIndex)"
            >
              {{ item.label }} (1)
            </button>
          </template>
        </div>

        <div class="flex items-center gap-2">
          <button
            type="button"
            class="inline-flex items-center gap-1 rounded-md border border-rose-400/30 bg-rose-500/10 px-2.5 py-1.5 text-xs font-semibold text-rose-200 hover:bg-rose-500/20 disabled:opacity-40"
            :disabled="isFinished || busy"
            @click="concede"
          >
            <Flag class="w-3.5 h-3.5" /> Concede
          </button>
          <button
            type="button"
            class="rounded-md bg-amber-500 px-3.5 py-1.5 text-xs font-bold text-slate-950 hover:bg-amber-400 disabled:opacity-40"
            :disabled="locked"
            @click="endTurn"
          >
            End Turn
          </button>
        </div>
      </div>

      <!-- Docked player hand (combat ability hand style) -->
      <div
        class="relative shrink-0 bg-slate-950/95 border-t border-white/10 px-3 py-2 flex gap-2 overflow-x-auto"
        @scroll.passive="handHover = null"
      >
        <div
          v-for="(card, idx) in match.you.hand"
          :key="`${card.id}-${idx}`"
          class="w-[120px] sm:w-[132px] aspect-[2/3] shrink-0 relative overflow-hidden rounded-xl transition-all bg-slate-900"
          :class="[
            selectedHandIndex === idx
              ? 'border-2 border-emerald-400 -translate-y-1 ring-2 ring-emerald-400/60'
              : !locked && card.cost <= match.you.ember
                ? `${RARITY_HAND_BORDER[card.rarity]} hover:-translate-y-1`
                : `${RARITY_HAND_BORDER[card.rarity]} opacity-55`,
          ]"
          @pointerenter="onHandEnter(card, $event)"
          @pointerleave="handHover = null"
          @contextmenu.prevent="inspectHandCard(card)"
        >
          <button
            type="button"
            class="absolute inset-0 w-full h-full text-left disabled:cursor-not-allowed cursor-pointer"
            :disabled="locked || card.cost > match.you.ember"
            :aria-label="`Play ${card.name} (${card.cost} Ember)`"
            @click="selectHandCard(idx, card)"
          >
            <img
              v-if="cardArtUrl(card.image_url)"
              :src="cardArtUrl(card.image_url)!"
              :alt="card.name"
              class="absolute inset-0 w-full h-full object-cover object-top"
            />
            <span
              v-if="innerRarityFrame(card.rarity)"
              class="pointer-events-none absolute inset-1 rounded-lg border"
              :class="innerRarityFrame(card.rarity)"
              aria-hidden="true"
            />
            <div class="absolute inset-x-0 bottom-0 flex flex-col gap-0.5 bg-gradient-to-t from-slate-950 via-slate-950/90 to-transparent px-2 pb-2 pt-12">
              <span class="text-xs font-bold text-white leading-tight truncate">{{ card.name }}</span>
              <p class="text-[10px] text-slate-300 leading-snug line-clamp-2">
                {{ card.rules_text }}
              </p>
              <div class="flex items-center justify-between text-[11px] pt-1 mt-0.5 border-t border-white/15">
                <span class="text-slate-400 text-[10px]">
                  {{ card.kind === 'SEAL' ? (card.duration ? `${card.duration}t` : 'Perm.') : '' }}
                </span>
                <span v-if="card.kind === 'FIGHTER'" class="font-bold text-slate-100">
                  {{ card.might }} / {{ card.endurance }}
                </span>
              </div>
            </div>
          </button>
          <div class="pointer-events-none absolute inset-x-0 top-0 flex items-center justify-between gap-1 bg-gradient-to-b from-slate-950/85 via-slate-950/40 to-transparent px-2 pt-1.5 pb-4">
            <div class="pointer-events-auto flex items-center gap-1 min-w-0">
              <span class="text-[10px] font-semibold uppercase text-slate-200">{{ card.kind }}</span>
              <button
                type="button"
                class="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-slate-950/75 text-slate-300 hover:bg-slate-800 hover:text-white transition-colors"
                aria-label="Inspect card details"
                title="Inspect card details"
                @click.stop="inspectHandCard(card)"
              >
                <Info class="w-3 h-3" />
              </button>
            </div>
            <span class="inline-flex items-center gap-0.5 rounded bg-slate-950/85 border border-amber-300/35 px-1.5 py-0.5 text-[11px] font-bold text-amber-300 shrink-0">
              <Flame class="w-3 h-3" />{{ card.cost }}
            </span>
          </div>
        </div>
      </div>
    </div>

    <DuelChronicle
      :collapsed="chronicleCollapsed"
      :entries="visibleLogs"
      :opponent-name="duel.opponent_name"
      :opponent-voice="duel.opponent_voice"
      :busy="busy"
      @toggle="toggleChronicle"
      @remark="emit('remark', $event)"
    />

    <!-- Floating card previews: arena fighters follow the cursor, hand cards open above the hand -->
    <DuelCardHoverPreview
      v-if="hoverInfo && hoverCardDef"
      :card="hoverCardDef"
      :fighter="hoverInfo.fighter"
      :position="{ left: `${hoverInfo.x}px`, top: `${hoverInfo.y}px` }"
    />
    <DuelCardHoverPreview
      v-else-if="handHover"
      :card="handHover.card"
      :fighter="null"
      :position="{ left: `${handHover.left}px`, bottom: `${handHover.bottom}px` }"
    />

    <DuelCardDetailModal
      :card="inspected?.card ?? null"
      :fighter="inspected?.fighter ?? null"
      @close="inspected = null"
    />
  </div>
</template>
