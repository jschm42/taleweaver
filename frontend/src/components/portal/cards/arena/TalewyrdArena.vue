<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { CombatSounds } from '@/components/game/combat/combatSounds'
import { useTrickReveal } from '@/composables/useTrickReveal'
import { audioService } from '@/services/audioService'
import { configState } from '@/store/config'
import { attackDieBonus, rollTime, type DiceRoll } from '@/utils/duelDice'
import { openingEvents } from '@/utils/duelOpening'
import { canAttackOnPath } from '@/utils/duelActions'
import { parseBanterDisplay } from '@/utils/banterDisplay'
import { remarkSpeaker, speakDuelLine, type DuelSpeaker } from '@/utils/duelSpeech'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'
import type { DuelLogEntry, DuelSide, DuelView, FighterInstance, RolledDie } from '@/types/cards'
import DuelTrickReveal from '../DuelTrickReveal.vue'
import { applyArenaStyle } from './arenaStyle'
import { boardLayout, pileCorners, type BoardLayout, type CenteredBox } from './boardLayout'
import { TalewyrdBoardRenderer } from './TalewyrdBoardRenderer'
import { TalewyrdEventPlayer, type FighterSpeaker } from './TalewyrdEventPlayer'
import type { BoardTarget, TalewyrdBoardSnapshot, TalewyrdFighterData } from './types'

const EVENT_TIMEOUT_MS = 9000
/** The last rolled die rests this long before the duel goes on. */
const ROLL_REST_MS = 300

const props = defineProps<{
  duel: DuelView
  /** Glowing paths and fighters while the player chooses where a move goes. */
  targets: BoardTarget[]
  selectedDie: RolledDie | null
  /** Own fighters that shine because a click opens their abilities. */
  abilityFighters: string[]
  fast?: boolean
  autoTts?: boolean
  fighterTts?: boolean
  reducedMotion?: boolean
}>()

const emit = defineEmits<{
  pathClick: [side: DuelSide, path: number]
  revealed: [count: number]
  playing: [isPlaying: boolean]
  hover: [fighter: TalewyrdFighterData | null, event: MouseEvent | null]
  inspect: [fighter: TalewyrdFighterData]
}>()

const host = ref<HTMLElement | null>(null)
const failed = ref(false)
const bubble = ref<{ name: string; tags: string[]; line: string; x: number; y: number } | null>(null)
const diceBoxes = ref<BoardLayout['dice'] | null>(null)
const sealBoxes = ref<BoardLayout['seals'] | null>(null)
const rolling = ref<Record<DuelSide, DiceRoll | null>>({ player: null, opponent: null })
const piles = ref<ReturnType<typeof pileCorners> | null>(null)
const sounds = new CombatSounds()
const { card: trick, reveal, dismiss: dismissTrick } = useTrickReveal(() => Boolean(props.fast))

let renderer: TalewyrdBoardRenderer | null = null
let player: TalewyrdEventPlayer | null = null
let ready = false
let seenCount = 0
let playing = false
const queue: DuelLogEntry[] = []

function placeWidgets(layout: BoardLayout): void {
  diceBoxes.value = layout.dice
  sealBoxes.value = layout.seals
  piles.value = pileCorners(layout, host.value?.clientHeight ?? 0)
}

function boxStyle({ x, y, w, h }: CenteredBox): Record<string, string> {
  return { left: `${x - w / 2}px`, top: `${y - h / 2}px`, width: `${w}px`, height: `${h}px` }
}

function isTarget(side: DuelSide, path: number): boolean {
  return props.targets.some((target) => target.side === side && target.path === path)
}

function canFighterAttack(f: FighterInstance | null): boolean {
  return f !== null && canAttackOnPath(props.duel.legal_actions, f.path)
}

function resolveImageUrl(raw: string | null | undefined): string | null {
  return raw && hasRenderableImagePath(raw) ? getImageUrl(raw) : null
}

function resolveCardMeta(cardId: string): { imageUrl: string | null; rarity: TalewyrdFighterData['rarity'] } {
  const def = props.duel.match.card_catalog[cardId]
  return {
    imageUrl: resolveImageUrl(def?.image_url),
    rarity: def?.rarity ?? 'COMMON',
  }
}

function toFighterData(
  f: FighterInstance | null,
  side: DuelSide,
  rolledDice: RolledDie[],
): TalewyrdFighterData | null {
  if (!f) return null
  const cardDef = props.duel.match.card_catalog[f.card_id]
  const die = f.attack_die_index !== null ? rolledDice[f.attack_die_index] : null
  const dieVal = die ? (die.resolved_value ?? (typeof die.raw_value === 'number' ? die.raw_value : null)) : null
  const canAtk = side === 'player' && canFighterAttack(f)
  return {
    uid: f.uid,
    cardId: f.card_id,
    name: f.name,
    imageUrl: resolveImageUrl(cardDef?.image_url),
    rarity: cardDef?.rarity ?? 'COMMON',
    path: f.path,
    side,
    might: f.might,
    mightBonus: f.might_bonus,
    endurance: f.endurance,
    maxEndurance: f.max_endurance,
    keywords: f.keywords,
    attackDieBonus: dieVal === null ? null : attackDieBonus(dieVal, f.keywords),
    canAttack: canAtk,
    blocking: Boolean(f.blocking),
    isDieTarget: (Boolean(props.selectedDie) && canAtk) || isTarget(side, f.path),
    hasAbility: side === 'player' && props.abilityFighters.includes(f.uid),
  }
}

function buildSnapshot(): TalewyrdBoardSnapshot {
  const m = props.duel.match
  return {
    variant: m.variant,
    roundNumber: m.round_number,
    activeSide: m.active_side,
    phase: m.phase,
    winner: m.winner,
    playerHero: {
      side: 'player',
      name: `${props.duel.player_name || 'You'} (${m.you.deck_name})`,
      portraitUrl: resolveImageUrl(props.duel.player_portrait),
      vitality: m.you.vitality,
      maxVitality: m.you.max_vitality,
      ember: m.you.ember,
      deckCount: m.you.deck_count,
      handCount: m.you.hand_count,
    },
    opponentHero: {
      side: 'opponent',
      name: props.duel.opponent_name,
      portraitUrl: resolveImageUrl(props.duel.opponent_portrait),
      vitality: m.opponent.vitality,
      maxVitality: m.opponent.max_vitality,
      ember: m.opponent.ember,
      deckCount: m.opponent.deck_count,
      handCount: m.opponent.hand_count,
    },
    playerPaths: m.you.paths.map((f) => toFighterData(f, 'player', m.you.rolled_dice)),
    opponentPaths: m.opponent.paths.map((f) => toFighterData(f, 'opponent', m.opponent.rolled_dice)),
    targets: props.targets,
    attackDieHighlight: Boolean(props.selectedDie),
  }
}

/** The board before the first turn, to play the opponent's opening turn on it. */
function untouchedBoard(board: TalewyrdBoardSnapshot): TalewyrdBoardSnapshot {
  const fresh = (hero: TalewyrdBoardSnapshot['playerHero']): TalewyrdBoardSnapshot['playerHero'] => ({
    ...hero,
    vitality: hero.maxVitality,
    ember: 0,
  })
  return {
    ...board,
    playerHero: fresh(board.playerHero),
    opponentHero: fresh(board.opponentHero),
    playerPaths: board.playerPaths.map(() => null),
    opponentPaths: board.opponentPaths.map(() => null),
  }
}

function triggerAutoTts(rawLine: string, fighter?: DuelSpeaker): void {
  if (!props.autoTts || !configState.isTtsEnabled) return
  if (fighter && !props.fighterTts) return
  const opponent = { name: props.duel.opponent_name, voice: props.duel.opponent_voice }
  speakDuelLine(rawLine, fighter ?? opponent, Boolean(fighter))
}

/** Where a bubble points: the opponent's portrait, or just above the middle of a card. */
function speechAnchor(board: TalewyrdBoardRenderer, fighter?: FighterSpeaker): { x: number; y: number } {
  if (!fighter) return board.portraitSpeechAnchor('opponent')
  const { x, y } = board.slotCenter(fighter.side, fighter.path)
  return { x, y: Math.max(100, y - 20) }
}

async function speak(rawLine: string, fighter?: FighterSpeaker): Promise<void> {
  if (!renderer) return
  const { tags, text } = parseBanterDisplay(rawLine)
  const anchor = speechAnchor(renderer, fighter)
  const x = Math.min(Math.max(anchor.x, 140), Math.max(140, renderer.width - 140))
  const name = fighter?.name ?? props.duel.opponent_name
  bubble.value = { name, tags, line: text, x, y: Math.max(76, anchor.y) }
  triggerAutoTts(rawLine, fighter)
  const minReadMs = Math.min(4600, 1600 + text.length * 40)
  try {
    await renderer.tween.wait(minReadMs)
  } finally {
    bubble.value = null
  }
}

async function revealTrick(cardId: string): Promise<void> {
  const card = props.duel.match.card_catalog[cardId]
  if (card) await reveal(card)
}

/** Tumbles dice in the tray of their side, in step with the board's speed. */
async function rollDice(side: DuelSide, indices: number[]): Promise<void> {
  if (!renderer) return
  const { tween } = renderer
  if (!props.reducedMotion) rolling.value[side] = { indices, speed: tween.speed }
  try {
    await tween.wait(rollTime(indices.length))
  } finally {
    rolling.value[side] = null
  }
  await tween.wait(ROLL_REST_MS)
}

function applySpeed(): void {
  if (!renderer?.tween) return
  renderer.tween.speed = props.reducedMotion ? 6 : props.fast ? 3 : 1
  renderer.calm = Boolean(props.reducedMotion)
}

async function withTimeout(task: Promise<unknown>): Promise<void> {
  let timer = 0
  const timedOut = await Promise.race([
    task.then(() => false),
    new Promise<boolean>((resolve) => {
      timer = window.setTimeout(() => resolve(true), EVENT_TIMEOUT_MS)
    }),
  ])
  window.clearTimeout(timer)
  if (timedOut) renderer?.tween.finishAll()
}

/** Fighters that meet hurt each other at the same moment, so both hits play together. */
function isStruckBack(entries: DuelLogEntry[]): boolean {
  return entries[0]?.kind === 'damage' && entries[1]?.kind === 'damage' && Boolean(entries[1].meta.strike_back)
}

async function drainQueue(): Promise<void> {
  if (playing || !player || !renderer) return
  playing = true
  emit('playing', true)
  while (queue.length > 0 && player) {
    const entries = queue.slice(0, isStruckBack(queue) ? 2 : 1)
    emit('revealed', seenCount - queue.length + entries.length)
    try {
      if (!document.hidden) await withTimeout(Promise.all(entries.map((entry) => player?.play(entry))))
    } catch (err) {
      console.warn('Talewyrd animation failed', err)
    }
    queue.splice(0, entries.length)
  }
  playing = false
  renderer?.sync(buildSnapshot(), true)
  emit('revealed', seenCount)
  emit('playing', false)
}

function onLogChange(): void {
  const logs = props.duel.match.log
  if (!ready || failed.value) {
    if (failed.value && logs.length > seenCount) {
      for (const entry of logs.slice(seenCount)) {
        if (entry.kind === 'banter') triggerAutoTts(entry.text)
        if (entry.kind === 'fighter_remark') triggerAutoTts(entry.text, remarkSpeaker(entry))
      }
    }
    seenCount = logs.length
    emit('revealed', seenCount)
    return
  }
  if (logs.length < seenCount) {
    queue.length = 0
    seenCount = logs.length
    renderer?.sync(buildSnapshot(), true)
    emit('revealed', seenCount)
    return
  }
  if (logs.length === seenCount) return
  queue.push(...logs.slice(seenCount))
  seenCount = logs.length
  if (!playing) void drainQueue()
}

watch(() => props.duel.match.log.length, onLogChange)
watch(
  () => [
    props.duel.id,
    props.targets,
    props.selectedDie,
    props.abilityFighters,
    props.duel.match.you.ember,
    props.duel.match.you.paths,
    props.duel.match.opponent.paths,
    props.duel.match.card_catalog,
  ],
  () => {
    if (ready && !playing) renderer?.sync(buildSnapshot(), true)
  },
  { deep: true },
)
watch(() => [props.fast, props.reducedMotion], applySpeed)

onMounted(async () => {
  sounds.preload()
  const font = host.value ? applyArenaStyle(host.value) : ''
  renderer = new TalewyrdBoardRenderer()
  renderer.onPathClick = (side, path) => emit('pathClick', side, path)
  renderer.onHover = (fighter, event) => emit('hover', fighter, event)
  renderer.onLayout = placeWidgets
  renderer.onInspect = (fighter) => emit('inspect', fighter)
  try {
    if (!host.value || !(await renderer.init(host.value, font))) return
  } catch (err) {
    console.warn('PixiJS Talewyrd arena unavailable', err)
    failed.value = true
    // Dice and piles are still needed to play without the animated board.
    if (host.value) placeWidgets(boardLayout(host.value.clientWidth, host.value.clientHeight))
    onLogChange()
    return
  }
  player = new TalewyrdEventPlayer(
    renderer,
    speak,
    sounds,
    resolveCardMeta,
    () => !(props.autoTts && configState.isTtsEnabled),
    revealTrick,
    rollDice,
  )
  ready = true
  applySpeed()
  const logs = props.duel.match.log
  seenCount = logs.length
  const opening = openingEvents(logs)
  const opponentBegan = opening.some((entry) => entry.kind === 'turn_start')
  renderer.sync(opponentBegan ? untouchedBoard(buildSnapshot()) : buildSnapshot(), true)
  emit('revealed', seenCount - (opponentBegan ? opening.length : 0))
  if (opening.length > 0) {
    playing = true
    emit('playing', true)
    await renderer.playIntro()
    playing = false
    queue.push(...opening)
    void drainQueue()
  }
})

onBeforeUnmount(() => {
  queue.length = 0
  player = null
  audioService.stop()
  sounds.dispose()
  renderer?.destroy()
  renderer = null
})
</script>

<template>
  <div class="relative w-full h-full min-h-[360px]">
    <div ref="host" class="absolute inset-0" aria-label="Talewyrd PixiJS Arena" role="img" />
    <template v-if="diceBoxes">
      <div class="absolute pointer-events-none" :style="boxStyle(diceBoxes.opponent)">
        <slot name="opponent-dice" :width="diceBoxes.opponent.w" :height="diceBoxes.opponent.h" :rolling="rolling.opponent" />
      </div>
      <div class="absolute z-[1] pointer-events-none" :style="boxStyle(diceBoxes.player)">
        <slot name="player-dice" :width="diceBoxes.player.w" :height="diceBoxes.player.h" :rolling="rolling.player" />
      </div>
    </template>
    <template v-if="sealBoxes">
      <div class="absolute z-[1] pointer-events-none" :style="boxStyle(sealBoxes.opponent)"><slot name="opponent-seals" /></div>
      <div class="absolute z-[1] pointer-events-none" :style="boxStyle(sealBoxes.player)"><slot name="player-seals" /></div>
    </template>
    <template v-if="piles">
      <div class="absolute z-[1]" :style="{ left: `${piles.opponent.x}px`, top: `${piles.opponent.y}px` }">
        <slot name="opponent-pile" />
      </div>
      <div class="absolute z-[1]" :style="{ left: `${piles.player.x}px`, top: `${piles.player.y}px` }">
        <slot name="player-pile" />
      </div>
    </template>
    <Transition name="tw-combat-bubble">
      <div
        v-if="bubble"
        class="tw-combat-bubble"
        :style="{ left: `${bubble.x}px`, top: `${bubble.y}px` }"
        role="status"
        aria-live="polite"
      >
        <span class="tw-combat-bubble-name">{{ bubble.name }}</span>
        <span
          v-for="tag in bubble.tags"
          :key="tag"
          class="inline-block mr-1 px-1 py-0.5 text-[10px] not-italic opacity-80"
        >
          {{ tag }}
        </span>
        {{ bubble.line }}
      </div>
    </Transition>
    <Transition name="tw-combat-bubble">
      <DuelTrickReveal v-if="trick" :card="trick" :opponent-name="duel.opponent_name" @close="dismissTrick" />
    </Transition>
    <div
      v-if="failed"
      class="absolute inset-0 flex items-center justify-center text-sm text-slate-200 italic"
    >
      Animated board unavailable on this device. Follow the match chronicle on the right.
    </div>
  </div>
</template>
