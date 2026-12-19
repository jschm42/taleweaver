<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { applySkinColors } from '@/components/game/combat/arena/palette'
import { CombatSounds } from '@/components/game/combat/combatSounds'
import { audioService } from '@/services/audioService'
import { configState } from '@/store/config'
import { attackDieBonus } from '@/utils/duelDice'
import { openingEvents } from '@/utils/duelOpening'
import { canAttackOnPath } from '@/utils/duelActions'
import { parseBanterDisplay } from '@/utils/banterDisplay'
import { remarkSpeaker, speakDuelLine, type DuelSpeaker } from '@/utils/duelSpeech'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'
import type { DuelLogEntry, DuelSide, DuelView, FighterInstance, RolledDie } from '@/types/cards'
import { DICE_ROW_H, type BoardLayout } from './boardLayout'
import { TalewyrdBoardRenderer } from './TalewyrdBoardRenderer'
import { TalewyrdEventPlayer, type FighterSpeaker } from './TalewyrdEventPlayer'
import type { TalewyrdBoardSnapshot, TalewyrdFighterData } from './types'

const EVENT_TIMEOUT_MS = 9000

const props = defineProps<{
  duel: DuelView
  summonHighlight: boolean
  selectedDie: RolledDie | null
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
const opponentDiceStyle = ref<Record<string, string>>({ top: '8px', right: '8px' })
const sounds = new CombatSounds()

let renderer: TalewyrdBoardRenderer | null = null
let player: TalewyrdEventPlayer | null = null
let ready = false
let seenCount = 0
let playing = false
const queue: DuelLogEntry[] = []

/** Keeps the dice on the last row of the opponent's status panel. */
function placeOpponentDice({ crest }: BoardLayout): void {
  const { x, y, w, h } = crest.opponent
  opponentDiceStyle.value = {
    left: `${x - w / 2 + 12}px`,
    top: `${y + h / 2 - DICE_ROW_H - 1}px`,
    width: `${w - 24}px`,
    height: `${DICE_ROW_H}px`,
  }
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
    isDieTarget: side === 'player' && Boolean(props.selectedDie) && canAtk,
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
      seals: m.you.seals,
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
      seals: m.opponent.seals,
    },
    playerPaths: m.you.paths.map((f) => toFighterData(f, 'player', m.you.rolled_dice)),
    opponentPaths: m.opponent.paths.map((f) => toFighterData(f, 'opponent', m.opponent.rolled_dice)),
    summonHighlight: props.summonHighlight,
    attackDieHighlight: Boolean(props.selectedDie),
  }
}

/** The board before the first turn, to play the opponent's opening turn on it. */
function untouchedBoard(board: TalewyrdBoardSnapshot): TalewyrdBoardSnapshot {
  const fresh = (hero: TalewyrdBoardSnapshot['playerHero']): TalewyrdBoardSnapshot['playerHero'] => ({
    ...hero,
    vitality: hero.maxVitality,
    ember: 0,
    seals: [],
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

function applySpeed(): void {
  if (!renderer?.tween) return
  renderer.tween.speed = props.reducedMotion ? 6 : props.fast ? 3 : 1
  renderer.calm = Boolean(props.reducedMotion)
}

async function withTimeout(task: Promise<void>): Promise<void> {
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

async function drainQueue(): Promise<void> {
  if (playing || !player || !renderer) return
  playing = true
  emit('playing', true)
  while (queue.length > 0 && player) {
    const entry = queue[0]
    emit('revealed', seenCount - queue.length + 1)
    try {
      if (!document.hidden) await withTimeout(player.play(entry))
    } catch (err) {
      console.warn('Talewyrd animation failed', err)
    }
    queue.shift()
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
    props.summonHighlight,
    props.selectedDie,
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
  if (host.value) applySkinColors(host.value)
  renderer = new TalewyrdBoardRenderer()
  renderer.onPathClick = (side, path) => emit('pathClick', side, path)
  renderer.onHover = (fighter, event) => emit('hover', fighter, event)
  renderer.onLayout = placeOpponentDice
  renderer.onInspect = (fighter) => emit('inspect', fighter)
  try {
    if (!host.value || !(await renderer.init(host.value))) return
  } catch (err) {
    console.warn('PixiJS Talewyrd arena unavailable', err)
    failed.value = true
    onLogChange()
    return
  }
  player = new TalewyrdEventPlayer(
    renderer,
    speak,
    sounds,
    resolveCardMeta,
    () => !(props.autoTts && configState.isTtsEnabled),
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
    <div class="absolute pointer-events-none" :style="opponentDiceStyle">
      <slot name="opponent-dice" />
    </div>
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
          class="inline-block mr-1 rounded px-1 py-0.5 text-[10px] not-italic bg-amber-400/15 text-amber-300/90 border border-amber-300/20"
        >
          {{ tag }}
        </span>
        {{ bubble.line }}
      </div>
    </Transition>
    <div
      v-if="failed"
      class="absolute inset-0 flex items-center justify-center text-sm text-slate-400 italic"
    >
      Animated board unavailable on this device. Follow the match chronicle on the right.
    </div>
  </div>
</template>
