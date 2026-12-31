<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { CombatEnemyState, CombatLogEntry, CombatPartyMember, CombatStat, CombatState } from '@/types'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'
import { ArenaRenderer, type ArenaView } from './arena/ArenaRenderer'
import type { CardData, ResourceStat } from './arena/CombatantCard'
import { ArenaEventPlayer } from './arena/eventPlayer'
import { applySkinColors } from './arena/palette'
import { CombatSounds } from './combatSounds'

const PLAYER_ID = 'PLAYER'
const EVENT_TIMEOUT_MS = 9000
const RESOURCES: ResourceStat[] = ['hp', 'mana', 'stamina']

const props = defineProps<{
  combat: CombatState
  selectedTargetId: string | null
  fast?: boolean
  reducedMotion?: boolean
}>()

const emit = defineEmits<{
  selectTarget: [id: string]
  revealed: [count: number]
  playing: [isPlaying: boolean]
  hover: [entityId: string | null, event: MouseEvent | null]
}>()

const host = ref<HTMLElement | null>(null)
const failed = ref(false)
const bubble = ref<{ name: string; line: string; x: number; y: number; flip: boolean } | null>(null)
const sounds = new CombatSounds()
let arena: ArenaRenderer | null = null
let player: ArenaEventPlayer | null = null
let ready = false
let seenCount = 0
let playing = false
const queue: CombatLogEntry[] = []

type Deltas = Record<string, Partial<Record<CombatStat, number>>>

function pendingInfo(entries: CombatLogEntry[]): { deltas: Deltas; outIds: Set<string>; engageIds: Set<string> } {
  const deltas: Deltas = {}
  const outIds = new Set<string>()
  const engageIds = new Set<string>()
  for (const entry of entries) {
    const data = entry.data
    if (!data) continue
    if ((data.kind === 'defeat' || data.kind === 'fled') && data.entity) outIds.add(data.entity)
    if (data.kind === 'engage' && data.entity) engageIds.add(data.entity)
    for (const effect of data.effects ?? []) {
      const bucket = (deltas[effect.entity] ||= {})
      bucket[effect.stat] = (bucket[effect.stat] ?? 0) + effect.delta
    }
  }
  return { deltas, outIds, engageIds }
}

function imageUrl(raw: string | null | undefined): string | null {
  return hasRenderableImagePath(raw) ? getImageUrl(raw as string) : null
}

function num(value: unknown, fallback = 0): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback
}

/** Final modifiers minus attribute changes that have not been animated yet. */
function rewindModifiers(id: string, modifiers: Partial<Record<CombatStat, number>> | undefined, deltas: Deltas): Partial<Record<CombatStat, number>> {
  const result = { ...(modifiers ?? {}) }
  for (const [stat, delta] of Object.entries(deltas[id] ?? {})) {
    if (RESOURCES.includes(stat as ResourceStat) || !delta) continue
    const key = stat as CombatStat
    result[key] = (result[key] ?? 0) - delta
  }
  return result
}

function resourceValues(id: string, source: Record<string, unknown>, deltas: Deltas): Record<ResourceStat, number> {
  const pending = deltas[id] ?? {}
  return {
    hp: num(source.hp) - (pending.hp ?? 0),
    mana: num(source.mana) - (pending.mana ?? 0),
    stamina: num(source.stamina) - (pending.stamina ?? 0),
  }
}

function initiativeOf(id: string): number | null {
  const entry = (props.combat.initiative ?? []).find((e) => e.id === id)
  return entry ? entry.total : null
}

function enemyCard(enemy: CombatEnemyState, info: ReturnType<typeof pendingInfo>): CardData {
  const values = resourceValues(enemy.id, enemy as unknown as Record<string, unknown>, info.deltas)
  const isOut = !info.outIds.has(enemy.id) && (enemy.defeated || enemy.fled)
  return {
    id: enemy.id,
    name: enemy.name,
    imageUrl: imageUrl(enemy.image_url),
    side: 'enemy',
    ...values,
    maxHp: num(enemy.max_hp, values.hp),
    maxMana: num(enemy.max_mana),
    maxStamina: num(enemy.max_stamina),
    modifiers: rewindModifiers(enemy.id, enemy.modifiers, info.deltas),
    engaged: !!enemy.engaged && !info.engageIds.has(enemy.id),
    out: isOut ? (enemy.fled ? 'fled' : 'defeated') : null,
    initiative: initiativeOf(enemy.id),
    marked: (props.combat.party ?? []).some((m) => m.mark_id === enemy.id),
  }
}

/** The companion's card on the protagonist's side; a downed companion is dimmed. */
function allyCard(member: CombatPartyMember, info: ReturnType<typeof pendingInfo>): CardData {
  const values = resourceValues(member.id, member as unknown as Record<string, unknown>, info.deltas)
  return {
    id: member.id,
    name: member.name,
    imageUrl: imageUrl(member.image_url),
    side: 'player',
    ally: true,
    ...values,
    maxHp: num(member.max_hp, values.hp),
    maxMana: num(member.max_mana),
    maxStamina: num(member.max_stamina),
    modifiers: rewindModifiers(member.id, member.modifiers, info.deltas),
    engaged: true,
    out: member.downed ? 'defeated' : null,
    initiative: initiativeOf(member.id),
  }
}

/**
 * Who has a card on the stage. Defeated enemies leave once their knock-out has played (their
 * loot is still collected on the server); bystanders stay off it unless picked as target.
 */
function isOnStage(enemy: CombatEnemyState, info: ReturnType<typeof pendingInfo>): boolean {
  if (enemy.defeated) return info.outIds.has(enemy.id)
  return !!enemy.engaged || !!enemy.fled || enemy.id === props.selectedTargetId
}

function buildView(pending: CombatLogEntry[]): ArenaView {
  const info = pendingInfo(pending)
  const p = props.combat.player
  const enemies = props.combat.enemies?.length ? props.combat.enemies : [props.combat.enemy]
  const playerValues = resourceValues(PLAYER_ID, p as unknown as Record<string, unknown>, info.deltas)
  return {
    player: {
      id: PLAYER_ID,
      name: p.name,
      imageUrl: imageUrl(p.image_url),
      side: 'player',
      ...playerValues,
      maxHp: num(p.max_hp, playerValues.hp),
      maxMana: num(p.max_mana),
      maxStamina: num(p.max_stamina),
      modifiers: rewindModifiers(PLAYER_ID, p.modifiers, info.deltas),
      engaged: true,
      out: null,
      initiative: initiativeOf(PLAYER_ID),
    },
    allies: (props.combat.party ?? []).map((m) => allyCard(m, info)),
    enemies: enemies.filter((e) => e && isOnStage(e, info)).map((e) => enemyCard(e, info)),
    selectedId: props.selectedTargetId,
    activeId: props.combat.active ? (props.combat.active_actor ?? null) : null,
  }
}

const BUBBLE_HALF_WIDTH = 130
const BUBBLE_MIN_TOP = 84

/** Comic bubble above the speaker's card; reading time grows with the line length. */
async function speak(entityId: string, line: string): Promise<void> {
  if (!arena) return
  const anchor = arena.cardTop(entityId)
  const card = arena.card(entityId)
  const x = Math.min(Math.max(anchor.x, BUBBLE_HALF_WIDTH + 8), arena.width - BUBBLE_HALF_WIDTH - 8)
  bubble.value = {
    name: card?.data.name ?? '',
    line,
    x,
    // Without room above the card the bubble overlaps the portrait instead.
    y: Math.max(anchor.y + 12, BUBBLE_MIN_TOP),
    flip: anchor.x > arena.width * 0.5,
  }
  try {
    await arena.tween.wait(Math.min(5200, 1800 + line.length * 45))
  } finally {
    bubble.value = null
  }
}

function applySpeed(): void {
  if (!arena?.tween) return
  arena.tween.speed = props.reducedMotion ? 6 : props.fast ? 3 : 1
  arena.calm = !!props.reducedMotion
}

/** Deals the cards in when a running fight opens; actions stay locked until it has played. */
async function playIntro(): Promise<void> {
  if (!arena || !props.combat.active || props.reducedMotion || document.hidden) return
  playing = true
  emit('playing', true)
  sounds.play('fight_start')
  try {
    await withTimeout(arena.playIntro())
  } catch (err) {
    console.warn('Combat intro failed', err)
  }
  playing = false
  emit('playing', false)
  // Events that arrived during the intro were queued; play them now.
  if (queue.length > 0) void drainQueue()
}

/** Waits for an animation, but fast-forwards it when it stalls or the tab goes to the background. */
async function withTimeout(task: Promise<void>): Promise<void> {
  let stopWatching = (): void => undefined
  const stalled = new Promise<boolean>((resolve) => {
    const onVisibilityChange = (): void => {
      if (document.hidden) resolve(true)
    }
    const timer = window.setTimeout(() => resolve(true), EVENT_TIMEOUT_MS)
    document.addEventListener('visibilitychange', onVisibilityChange)
    stopWatching = () => {
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  })
  try {
    // Skipping to the end keeps the sequence from running on underneath the next event.
    if (await Promise.race([task.then(() => false), stalled])) await arena?.tween.skipThrough(task)
  } finally {
    stopWatching()
  }
}

async function drainQueue(): Promise<void> {
  if (playing || !player || !arena) return
  playing = true
  emit('playing', true)
  arena.sync(buildView(queue), true)
  while (queue.length > 0 && player) {
    const entry = queue[0]
    emit('revealed', seenCount - queue.length + 1)
    try {
      // Background tabs pause requestAnimationFrame; skip the show instead of stalling.
      if (!document.hidden) await withTimeout(player.play(entry.data))
    } catch (err) {
      console.warn('Combat animation failed', err)
    }
    queue.shift()
  }
  playing = false
  arena?.sync(buildView([]), true)
  emit('revealed', seenCount)
  emit('playing', false)
}

function onLogChange(): void {
  const logs = props.combat.log ?? []
  if (!ready || failed.value) {
    seenCount = logs.length
    emit('revealed', seenCount)
    return
  }
  if (logs.length < seenCount) {
    queue.length = 0
    seenCount = logs.length
    arena?.sync(buildView([]), true)
    emit('revealed', seenCount)
    return
  }
  if (logs.length === seenCount) return
  queue.push(...logs.slice(seenCount))
  seenCount = logs.length
  if (playing) {
    arena?.sync(buildView(queue), false)
    return
  }
  void drainQueue()
}

watch(() => props.combat.log?.length ?? 0, onLogChange)
watch(
  () => [props.selectedTargetId, props.combat.active_actor, props.combat.enemies, props.combat.party, props.combat.player, props.combat.initiative],
  () => {
    if (ready) arena?.sync(buildView(queue), !playing)
  },
)
watch(() => [props.fast, props.reducedMotion], applySpeed)

onMounted(async () => {
  sounds.preload()
  if (host.value) applySkinColors(host.value)
  arena = new ArenaRenderer()
  arena.onSelect = (id) => emit('selectTarget', id)
  arena.onHover = (id, event) => {
    if (!props.combat?.active) {
      emit('hover', null, null)
      return
    }
    emit('hover', id, event)
  }
  try {
    if (!host.value || !(await arena.init(host.value))) return
  } catch (err) {
    console.warn('Pixi arena unavailable, falling back to text mode', err)
    failed.value = true
    onLogChange()
    return
  }
  player = new ArenaEventPlayer(arena, speak, sounds)
  ready = true
  applySpeed()
  const logs = props.combat.log ?? []
  seenCount = logs.length
  if (props.combat.active && (props.combat.round ?? 1) === 1) {
    const openingBanter = logs.find((e) => e.data?.kind === 'banter')
    if (openingBanter) queue.push(openingBanter)
  }
  arena.sync(buildView(queue), true)
  emit('revealed', seenCount)
  await playIntro()
  if (queue.length > 0) void drainQueue()
})

onBeforeUnmount(() => {
  queue.length = 0
  player = null
  sounds.dispose()
  arena?.destroy()
  arena = null
})
</script>

<template>
  <div class="relative tw-arena-canvas w-full h-full min-h-[260px]">
    <div ref="host" class="absolute inset-0" aria-label="Combat arena" role="img"></div>
    <Transition name="tw-combat-bubble">
      <div
        v-if="bubble"
        class="tw-combat-bubble"
        :class="{ 'is-flipped': bubble.flip }"
        :style="{ left: `${bubble.x}px`, top: `${bubble.y}px` }"
        role="status"
        aria-live="polite"
      >
        <span class="tw-combat-bubble-name">{{ bubble.name }}</span>
        {{ bubble.line }}
      </div>
    </Transition>
    <div v-if="failed" class="absolute inset-0 flex items-center justify-center text-sm text-slate-400 italic">
      Animated arena unavailable on this device. Follow the battle chronicle.
    </div>
  </div>
</template>
