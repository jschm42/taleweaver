<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'
import { RotateCcw, ScrollText, Trophy } from 'lucide-vue-next'
import type {
  CardDefinition,
  DuelAction,
  DuelSide,
  DuelView,
  FighterInstance,
  RolledDie,
} from '@/types/cards'
import { useAbilityPanel } from '@/composables/useAbilityPanel'
import { useConfirm } from '@/composables/useDialogs'
import { useDuelMove } from '@/composables/useDuelMove'
import { useCompactDock } from '@/composables/useViewport'
import { useDuelPreview } from '@/composables/useDuelPreview'
import { arenaFloor } from '@/utils/arenaFloor'
import { canAttackOnPath, hasMovesLeft, stanceAction, type FighterAbility } from '@/utils/duelActions'
import { attackDieBonus, diceFromLog } from '@/utils/duelDice'
import { playableCards } from '@/utils/duelMoves'
import { sealsFromLog, type LoggedSeal } from '@/utils/duelSeals'
import DuelAbilityPanel from './DuelAbilityPanel.vue'
import DuelChronicle from './DuelChronicle.vue'
import DuelCardDetailModal from './DuelCardDetailModal.vue'
import DuelCardHoverPreview from './DuelCardHoverPreview.vue'
import DuelDiceTray from './DuelDiceTray.vue'
import DuelDiscardButton from './DuelDiscardButton.vue'
import DuelDiscardModal from './DuelDiscardModal.vue'
import DuelHand from './DuelHand.vue'
import DuelMoveBar from './DuelMoveBar.vue'
import DuelSealSlots from './DuelSealSlots.vue'
import DuelTurnControls from './DuelTurnControls.vue'
import type { TalewyrdFighterData } from './arena/types'

const TalewyrdArena = defineAsyncComponent(() => import('./arena/TalewyrdArena.vue'))

const LOW_VITALITY_RATIO = 0.25
const CHRONICLE_STORAGE_KEY = 'tw_card_duel_chronicle_collapsed'

const props = defineProps<{
  duel: DuelView
  busy: boolean
  /** The opponent weighs its turn. */
  thinking?: boolean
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
const selectedDieIndex = ref<number | null>(null)
const starChoice = ref<number>(6)
const chronicleCollapsed = ref(readChronicleCollapsed())
/** On phones the chronicle opens over the board, so the board gets the whole screen. */
const isCompact = useCompactDock()
const chronicleSheetOpen = ref(false)
const { preview: hoverInfo, previewFighter, previewSeal } = useDuelPreview()
const inspected = ref<{ card: CardDefinition; fighter: FighterInstance | null } | null>(null)

const shownPile = ref<DuelSide | null>(null)

const match = computed(() => props.duel.match)
const floor = computed(() => arenaFloor(props.duel.arena?.image_url))
const pileSizes = computed(() => ({ own: match.value.you.discard_count, enemy: match.value.opponent.discard_count }))
const hoverPiles = computed(() => {
  const { own, enemy } = pileSizes.value
  return hoverInfo.value?.side === 'opponent' ? { own: enemy, enemy: own } : { own, enemy }
})
const move = useDuelMove(() => props.duel, (action) => emit('action', action))
const { pending: pendingMove, step: moveStep, places: movePlaces, seals: moveSeals } = move
const isFinished = computed(() => match.value.phase === 'finished')
const outcomeShown = computed(() => isFinished.value && !arenaPlaying.value)
const isMyTurn = computed(() => !isFinished.value && match.value.active_side === 'player')
const locked = computed(() => props.busy || arenaPlaying.value || !isMyTurn.value)

const lowHealth = computed(() => {
  if (arenaPlaying.value || isFinished.value) return false
  const max = Math.max(1, match.value.you.max_vitality)
  return match.value.you.vitality > 0 && match.value.you.vitality / max <= LOW_VITALITY_RATIO
})

const playable = computed(() => playableCards(props.duel.legal_actions))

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

const abilityPanel = useAbilityPanel(
  () => props.duel,
  () => ({ resting: locked.value || pendingMove.value !== null, attacking: selectedDie.value !== null }),
)
const { fighter: panelFighter, shining: abilityFighters } = abilityPanel

const canReroll = computed(
  () =>
    !locked.value &&
    selectedDie.value !== null &&
    !selectedDie.value.assigned_to &&
    match.value.you.ember >= 1 &&
    (!match.value.you.reroll_used || match.value.you.extra_rerolls > 0),
)

const canTrade = computed(
  () => !locked.value && props.duel.legal_actions.some((action) => action.kind === 'trade_die_ember'),
)

const starValueOptions = computed(() => {
  const sides = selectedDie.value?.sides || 6
  return Array.from({ length: sides }, (_, idx) => idx + 1)
})

const nothingLeft = computed(() => !locked.value && !hasMovesLeft(props.duel.legal_actions))

const dieCanAttack = computed(() =>
  props.duel.legal_actions.some(
    (action) => action.kind === 'assign_die_attack' && action.die_index === selectedDieIndex.value,
  ),
)

const fighterHint = computed(() => {
  const ability = abilityFighters.value.length > 0 ? ' Click a shining fighter to use its ability.' : ''
  const canBlock = props.duel.legal_actions.some((action) => action.kind === 'block')
  return ability + (canBlock ? ' Ready fighters attack at turn end; click a fighter to let it block.' : '')
})

const hint = computed(() => {
  if (isFinished.value) return ''
  if (props.thinking) return `${props.duel.opponent_name} is thinking...`
  if (selectedDie.value && !dieCanAttack.value) return `No fighter can attack with this die now.${fighterHint.value}`
  if (selectedDie.value) return `Or click a glowing fighter to attack: +${selectedDieDamage.value} damage.`
  if (locked.value) return isMyTurn.value ? '' : 'Your opponent is playing.'
  return nothingLeft.value
    ? `Nothing left to play. End your turn.${fighterHint.value}`
    : `Choose a card or a die.${fighterHint.value}`
})

const visibleLogs = computed(() => match.value.log.slice(0, revealedCount.value))
// From the revealed events, so the dice change in step with the animations.
const opponentDice = computed(() => diceFromLog(visibleLogs.value, 'opponent'))
const ownSeals = computed(() => sealsFromLog(visibleLogs.value, 'player'))
const opponentSeals = computed(() => sealsFromLog(visibleLogs.value, 'opponent'))
const ownDice = computed(() => diceFromLog(visibleLogs.value, 'player'))

const hoverCardDef = computed(() =>
  hoverInfo.value ? match.value.card_catalog[hoverInfo.value.cardId] ?? null : null,
)

function readChronicleCollapsed(): boolean {
  try {
    return window.localStorage.getItem(CHRONICLE_STORAGE_KEY) === '1'
  } catch {
    return false
  }
}

function toggleChronicle(): void {
  if (isCompact.value) {
    chronicleSheetOpen.value = !chronicleSheetOpen.value
    return
  }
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

function clearSelection(): void {
  move.cancel()
  selectedDieIndex.value = null
}

function selectHandCard(idx: number, card: CardDefinition): void {
  if (locked.value) return
  selectedDieIndex.value = null
  move.playCard(idx, card)
}

function selectDie(idx: number): void {
  const die = match.value.you.rolled_dice[idx]
  if (locked.value || !die || die.assigned_to) return
  if (pendingMove.value && pendingMove.value.diceCount > 0) {
    move.toggleDie(idx)
    return
  }
  move.cancel()
  if (selectedDieIndex.value === idx) {
    selectedDieIndex.value = null
    return
  }
  selectedDieIndex.value = idx
  starChoice.value = die.sides
}

function onArenaPathClick(side: DuelSide, pathIdx: number): void {
  hoverInfo.value = null
  if (locked.value || move.choosePlace(side, pathIdx) || side !== 'player') return
  if (selectedDie.value && selectedDieIndex.value !== null && canAttackOnPath(props.duel.legal_actions, pathIdx)) {
    const action: DuelAction = {
      kind: 'assign_die_attack',
      die_index: selectedDieIndex.value,
      path: pathIdx,
    }
    if (selectedDie.value.is_star) action.star_value = starChoice.value
    emit('action', action)
    clearSelection()
    return
  }
  if (pendingMove.value || abilityPanel.open(pathIdx) || selectedDie.value) return
  const stance = stanceAction(props.duel.legal_actions, pathIdx)
  if (stance) emit('action', stance)
}

function glowingSeals(side: DuelSide): string[] {
  return moveSeals.value.filter((seal) => seal.side === side).map((seal) => seal.uid)
}

/** Answers the current move with the seal, or shows its card. */
function selectSeal(side: DuelSide, seal: LoggedSeal): void {
  hoverInfo.value = null
  if (!locked.value && move.chooseSeal(side, seal.uid)) return
  const card = match.value.card_catalog[seal.cardId]
  if (card) inspected.value = { card, fighter: null }
}

function inspectFighter(fighterData: TalewyrdFighterData): void {
  const card = match.value.card_catalog[fighterData.cardId]
  if (!card) return
  const pool = fighterData.side === 'player' ? match.value.you.paths : match.value.opponent.paths
  const liveFighter = pool[fighterData.path] ?? null
  inspected.value = { card, fighter: liveFighter }
  hoverInfo.value = null
}

function startAbility(offer: FighterAbility): void {
  abilityPanel.close()
  if (locked.value) return
  move.useAbility(offer, selectedDieIndex.value)
  selectedDieIndex.value = null
}

function changeStance(action: DuelAction): void {
  abilityPanel.close()
  if (!locked.value) emit('action', action)
}

function inspectPanelFighter(): void {
  const fighter = panelFighter.value
  const card = fighter && match.value.card_catalog[fighter.card_id]
  abilityPanel.close()
  if (card) inspected.value = { card, fighter }
}

function tradeDieForEmber(): void {
  if (selectedDieIndex.value === null || !canTrade.value) return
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
    message: 'Forfeit this TaleClash duel? It will count as a loss.',
    confirmLabel: 'Concede',
    danger: true,
  })
  if (ok) emit('action', { kind: 'concede' })
}
</script>

<template>
  <div
    class="relative flex-1 min-h-0 grid grid-cols-1 gap-3"
    :class="isCompact ? 'grid-rows-1' : chronicleCollapsed ? 'md:grid-cols-[minmax(0,1fr)_44px]' : 'md:grid-cols-[minmax(0,1fr)_340px]'"
  >
    <!-- Left tabletop stage -->
    <div
      class="tw-combat-stage relative overflow-hidden flex flex-col"
      :class="{
        'min-h-0 is-compact': isCompact,
        'min-h-[500px]': !isCompact,
        'is-victory': outcomeShown && match.winner === 'player',
        'is-defeat': outcomeShown && match.winner !== 'player',
        'is-low-health': lowHealth,
      }"
    >
      <div v-bind="floor" aria-hidden="true" />
      <div class="tw-combat-vignette absolute inset-0 pointer-events-none" aria-hidden="true" />

      <!-- PixiJS arena -->
      <div class="relative flex-1" :class="isCompact ? 'min-h-0 min-w-0' : 'min-h-[340px]'">
        <TalewyrdArena
          :duel="duel"
          :targets="movePlaces"
          :selected-die="selectedDie"
          :ability-fighters="abilityFighters"
          :fast="fast"
          :auto-tts="autoTts"
          :fighter-tts="fighterTts"
          :reduced-motion="reducedMotion"
          @path-click="onArenaPathClick"
          @revealed="revealedCount = $event"
          @playing="onPlaying"
          @hover="previewFighter"
          @inspect="inspectFighter"
        >
          <template #opponent-pile>
            <DuelDiscardButton :label="`Discard pile of ${duel.opponent_name}`" :count="pileSizes.enemy" @open="shownPile = 'opponent'" />
          </template>
          <template #player-pile>
            <DuelDiscardButton label="Your discard pile" :count="pileSizes.own" @open="shownPile = 'player'" />
          </template>
          <template #opponent-seals>
            <DuelSealSlots
              :label="`Seals of ${duel.opponent_name}`"
              :seals="opponentSeals"
              :catalog="match.card_catalog"
              :choosable="glowingSeals('opponent')"
              verb="Break"
              @select="selectSeal('opponent', $event)"
              @hover="(seal, event) => previewSeal('opponent', seal, event)"
            />
          </template>
          <template #player-seals>
            <DuelSealSlots
              label="Your seals"
              :seals="ownSeals"
              :catalog="match.card_catalog"
              :choosable="glowingSeals('player')"
              verb="Replace"
              @select="selectSeal('player', $event)"
              @hover="(seal, event) => previewSeal('player', seal, event)"
            />
          </template>
          <template #opponent-dice="box">
            <DuelDiceTray v-bind="box" :label="`Dice of ${duel.opponent_name}`" :dice="opponentDice" />
          </template>
          <template #player-dice="box">
            <DuelDiceTray
              v-bind="box"
              label="Your dice"
              :dice="ownDice"
              :selectable="!locked"
              :selected-index="selectedDieIndex"
              :sacrificed="pendingMove?.picked"
              :choosable="pendingMove && pendingMove.diceCount > 0 ? pendingMove.diceOptions : null"
              @select="selectDie"
            />
          </template>
        </TalewyrdArena>

        <!-- Post-match overlay -->
        <Transition name="tw-combat-outcome">
          <div
            v-if="outcomeShown"
            class="tw-combat-outcome"
            :class="match.winner === 'player' ? 'is-victory' : 'is-defeat'"
            role="status"
          >
            <Trophy class="tw-combat-outcome-title w-8 h-8 mx-auto mb-1" />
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
                class="tw-dialog-button tw-dialog-button--ghost !px-5 !py-2"
                @click="emit('back')"
              >
                Back to lobby
              </button>
            </div>
          </div>
        </Transition>
      </div>

      <div class="tw-duel-tray relative flex min-w-0 shrink-0 flex-col">
        <!-- Always there, so the board keeps its size: what to do next, or the choices for a die -->
        <div class="tw-duel-bar relative flex min-h-[46px] shrink-0 items-center gap-1.5 overflow-x-auto whitespace-nowrap px-3 py-1.5 text-xs">
          <DuelMoveBar
            v-if="pendingMove && moveStep"
            :move="pendingMove"
            :step="moveStep"
            :locked="locked"
            @confirm="move.confirm()"
            @cancel="move.cancel()"
          />
          <template v-else-if="selectedDie">
            <select
              v-if="selectedDie.is_star"
              v-model.number="starChoice"
              aria-label="Choose Star die value"
              class="tw-duel-field px-2 py-1 text-xs"
            >
              <option v-for="v in starValueOptions" :key="v" :value="v">Star = {{ v }}</option>
            </select>
            <button
              type="button"
              class="tw-duel-button tw-duel-tone-gold px-2 py-1 text-xs font-semibold"
              :disabled="!canTrade"
              @click="tradeDieForEmber"
            >
              {{ canTrade ? '+1 Ember' : '+1 Ember (used this turn)' }}
            </button>
            <button
              type="button"
              class="inline-flex items-center gap-1 tw-duel-button tw-duel-tone-info px-2 py-1 text-xs font-semibold"
              :disabled="!canReroll"
              @click="rerollDie"
            >
              <RotateCcw class="w-3.5 h-3.5" /> Reroll (1)
            </button>
            <span class="pl-1">{{ hint }}</span>
          </template>
          <!-- It may take two lines on narrow boards. -->
          <span v-else-if="hint" class="whitespace-normal pr-1 leading-tight">{{ hint }}</span>
          <button
            v-if="isCompact"
            type="button"
            class="tw-duel-button sticky right-0 ml-auto inline-flex h-9 w-9 shrink-0 items-center justify-center"
            aria-label="Open chronicle"
            @click="toggleChronicle"
          >
            <ScrollText class="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <!-- Hand and turn controls -->
        <div class="tw-duel-bar relative flex shrink-0 gap-3 px-3 py-2">
          <DuelHand
            :hand="match.you.hand"
            :playable="playable"
            :locked="locked"
            :selected-index="pendingMove?.handIndex ?? null"
            :piles="pileSizes"
            @select="selectHandCard"
            @inspect="inspected = { card: $event, fighter: null }"
          />
          <DuelTurnControls
            :my-turn="isMyTurn"
            :locked="locked"
            :can-concede="!isFinished && !busy"
            :nothing-left="nothingLeft"
            @end-turn="endTurn"
            @concede="concede"
          />
        </div>
      </div>
    </div>

    <DuelChronicle
      v-if="!isCompact || chronicleSheetOpen"
      :class="{ 'absolute inset-0 z-30': isCompact }"
      :collapsed="!isCompact && chronicleCollapsed"
      :entries="visibleLogs"
      :opponent-name="duel.opponent_name"
      :opponent-voice="duel.opponent_voice"
      :busy="busy"
      @toggle="toggleChronicle"
      @remark="emit('remark', $event)"
    />

    <!-- Floating card preview: arena fighters and seals follow the cursor. Paying dice needs the buttons it would cover. -->
    <DuelCardHoverPreview
      v-if="hoverInfo && hoverCardDef && moveStep !== 'dice' && moveStep !== 'confirm'"
      :card="hoverCardDef"
      :fighter="hoverInfo.fighter"
      :seal-note="hoverInfo.sealNote"
      :piles="hoverPiles"
      :position="{ left: `${hoverInfo.x}px`, top: `${hoverInfo.y}px` }"
    />

    <DuelAbilityPanel
      v-if="panelFighter"
      :fighter="panelFighter"
      :card="match.card_catalog[panelFighter.card_id]"
      :abilities="abilityPanel.abilities.value"
      :stance="stanceAction(duel.legal_actions, panelFighter.path)"
      @use="startAbility"
      @stance="changeStance"
      @inspect="inspectPanelFighter"
      @close="abilityPanel.close()"
    />

    <DuelDiscardModal
      v-if="shownPile"
      :title="shownPile === 'player' ? 'Your discard pile' : `Discard pile of ${duel.opponent_name}`"
      :card-ids="(shownPile === 'player' ? match.you : match.opponent).discard ?? []"
      :catalog="match.card_catalog"
      @close="shownPile = null"
      @inspect="(card) => { shownPile = null; inspected = { card, fighter: null } }"
    />

    <DuelCardDetailModal
      :card="inspected?.card ?? null"
      :fighter="inspected?.fighter ?? null"
      @close="inspected = null"
    />
  </div>
</template>
