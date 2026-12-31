<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { FastForward, Maximize2, Minimize2, ScrollText } from 'lucide-vue-next'
import type { CharacterSheet, CombatEnemyState, CombatState, InventoryItem } from '@/types'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'
import { useCompactDock } from '@/composables/useViewport'
import { useDialogSkin } from '@/skins/dialogSkin'
import { audioDuck } from '@/store/audioPreferences'
import { audioService } from '@/services/audioService'
import { useFocusTrap } from '@/components/ui/focusTrap'
import CombatAbilityHand from './combat/CombatAbilityHand.vue'
import CombatAudioToggles from './combat/CombatAudioToggles.vue'
import CombatBystanders from './combat/CombatBystanders.vue'
import CombatItemTray from './combat/CombatItemTray.vue'
import CombatLogPanel from './combat/CombatLogPanel.vue'
import CombatLootDialog from './combat/CombatLootDialog.vue'
import InitiativeTrack from './combat/InitiativeTrack.vue'
import { playbackTurnOrder, settledTurnOrder, type TurnOrder } from './combat/turnOrder'

// PixiJS is only downloaded once a fight actually opens.
const CombatArena = defineAsyncComponent(() => import('./combat/CombatArena.vue'))
const FAST_STORAGE_KEY = 'taleweaver.combat.fast'
/** Background audio plays at this share of its volume while the fight's sound effects run. */
const COMBAT_AUDIO_DUCK = 0.55
/** At or below this share of max HP the stage warns with a pulsing red vignette. */
const LOW_HEALTH_RATIO = 0.25
const OUTCOME_TITLES = {
  victory: 'Victory',
  defeat: 'Defeat',
  escaped: 'Escaped',
  knocked_out: 'Knocked Out',
} as const

const props = defineProps<{
  open: boolean
  combat: CombatState | null
  consumables: InventoryItem[]
  npcMetadata: Record<string, any>
  playerSheet: CharacterSheet | null
  evaluating?: boolean
  isDebug?: boolean
  sceneImage?: string | null
}>()

const emit = defineEmits<{
  attack: [targetId: string | null, weaponId: string | null]
  run: []
  rest: []
  special: [id: string, targetId: string | null]
  /** Companion focus: the target to mark, or null to lift the mark. */
  mark: [targetId: string | null]
  consume: [name: string]
  lootTake: [item: InventoryItem]
  lootLeave: [item: InventoryItem]
  lootDone: []
  /** A lost fight was acknowledged; the adventure is over, so nothing is sent to the server. */
  defeatDismissed: []
  lootTakeAll: []
  entityHover: [entity: any, event: MouseEvent]
  entityLeave: []
  debugWin: []
  debugLoose: []
}>()

const { activeSkin, skinStyle } = useDialogSkin()
const isRendered = computed(() => !!(props.open && props.combat))
const sceneBackground = computed(() => (
  hasRenderableImagePath(props.sceneImage) ? `url("${getImageUrl(props.sceneImage as string)}")` : null
))
const revealedCount = ref(0)
const arenaPlaying = ref(false)
/** False until the arena reports its first log position; without an arena nothing is held back. */
const arenaReady = ref(false)
const panel = ref<HTMLElement | null>(null)
const selectedTargetId = ref<string | null>(null)
const fast = ref(readFastPreference())
/** On phones the log and the bystanders open over the stage, so the cards get the whole screen. */
const isCompact = useCompactDock()
const logOpen = ref(false)
const prefersReducedMotion = ref(false)
const isBrowserFullscreen = ref(false)
const canUseBrowserFullscreen = typeof document !== 'undefined' && !!document.fullscreenEnabled
let motionQuery: MediaQueryList | null = null

/**
 * Hides the browser chrome on top of the viewport-filling dialog. The whole page goes
 * fullscreen (not just the dialog) so teleported tooltips stay visible.
 */
async function toggleBrowserFullscreen(): Promise<void> {
  try {
    if (document.fullscreenElement) {
      await document.exitFullscreen()
      return
    }
    await document.documentElement.requestFullscreen()
  } catch (err) {
    console.warn('Fullscreen request failed', err)
  }
}

function onFullscreenChange(): void {
  isBrowserFullscreen.value = !!document.fullscreenElement
}

function leaveBrowserFullscreen(): void {
  if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined)
}

watch(isRendered, (rendered) => {
  audioDuck.value = rendered ? COMBAT_AUDIO_DUCK : 1
  if (rendered) {
    audioService.unlock()
    return
  }
  leaveBrowserFullscreen()
  // An arena closed in the middle of an animation cannot report its end any more.
  arenaPlaying.value = false
  arenaReady.value = false
  revealedCount.value = 0
}, { immediate: true })

// A fight cannot be dismissed, so Esc does nothing.
useFocusTrap(panel, isRendered, { onEscape: () => undefined })

function onRevealed(count: number): void {
  arenaReady.value = true
  revealedCount.value = count
}

function readFastPreference(): boolean {
  try {
    return window.localStorage.getItem(FAST_STORAGE_KEY) === '1'
  } catch {
    return false
  }
}

function toggleFast(): void {
  fast.value = !fast.value
  try {
    window.localStorage.setItem(FAST_STORAGE_KEY, fast.value ? '1' : '0')
  } catch {
    // Preference simply isn't remembered.
  }
}

const enemies = computed<CombatEnemyState[]>(() => {
  const c = props.combat
  if (!c) return []
  return c.enemies?.length ? c.enemies : c.enemy ? [c.enemy] : []
})

function isAlive(enemy: CombatEnemyState | undefined): boolean {
  return !!enemy && !enemy.defeated && !enemy.fled && (enemy.hp ?? 0) > 0
}

const selectedTarget = computed(() => enemies.value.find((e) => e.id === selectedTargetId.value) ?? null)
/** NPCs in the scene who have not joined the fight; they are listed apart from the stage. */
const bystanders = computed(() => enemies.value.filter((e) => !e.engaged && isAlive(e)))
const fighterCount = computed(() => enemies.value.length - bystanders.value.length)

function onBystanderHover(id: string, event: MouseEvent): void {
  if (isLootPhase.value || isFinished.value) {
    emit('entityLeave')
    return
  }
  const entity = tooltipFor(id)
  if (entity) emit('entityHover', entity, event)
}

function ensureValidTarget(): void {
  if (isAlive(selectedTarget.value ?? undefined)) return
  const list = enemies.value
  const preferred = list.find((e) => e.id === props.combat?.target_id)
  const fallback = [preferred, ...list.filter((e) => e.engaged), ...list].find(isAlive)
  selectedTargetId.value = fallback?.id ?? null
}

watch(() => [props.combat?.target_id, enemies.value], ensureValidTarget, { immediate: true, deep: false })

function selectTarget(id: string): void {
  const enemy = enemies.value.find((e) => e.id === id)
  if (isAlive(enemy)) selectedTargetId.value = id
}

const logs = computed(() => props.combat?.log ?? [])
const visibleLogs = computed(() => logs.value.slice(0, revealedCount.value))
const lootItems = computed(() => props.combat?.loot_items ?? [])
const isLootPhase = computed(() => !!props.combat?.loot_pending)
const isFinished = computed(() => !!props.combat && !props.combat.active)
const isPlayerTurn = computed(() => !!props.combat?.active && props.combat.turn === 'player')
/** The server state is ahead of the stage: log entries are still being played or wait for it. */
const isResolving = computed(() => arenaPlaying.value || (arenaReady.value && revealedCount.value < logs.value.length))
const turnOrder = computed<TurnOrder | null>(() => {
  if (!props.combat) return null
  return isResolving.value
    ? playbackTurnOrder(props.combat, revealedCount.value, arenaPlaying.value)
    : settledTurnOrder(props.combat)
})
const actionsLocked = computed(() => !!props.evaluating || isResolving.value || !isPlayerTurn.value)

const turnLabel = computed(() => {
  if (isResolving.value || props.evaluating) return 'resolving'
  if (isFinished.value) return OUTCOME_TITLES[outcomeKind.value]
  return isPlayerTurn.value ? 'your move' : 'enemy'
})

/** The result is announced on the stage once the last animation has played. */
const outcomeShown = computed(() => isFinished.value && !isResolving.value)
const outcomeKind = computed<keyof typeof OUTCOME_TITLES>(() => {
  const outcome = props.combat?.outcome
  // Knocked out (respawn mode): the protagonist wakes up at the revival point.
  return outcome === 'defeat' || outcome === 'escaped' || outcome === 'knocked_out' ? outcome : 'victory'
})

/** Closes a finished fight. After a defeat the adventure ending follows in the story feed. */
function finishFight(): void {
  if (outcomeKind.value === 'defeat') {
    emit('defeatDismissed')
    return
  }
  emit('lootDone')
}

function asInt(value: unknown, fallback = 0): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback
}

const lowHealth = ref(false)

function refreshLowHealth(): void {
  // The server state is ahead of the arena; wait until the hit has been shown.
  if (arenaPlaying.value) return
  const hp = asInt(props.combat?.player?.hp)
  const maxHp = asInt(props.combat?.player?.max_hp)
  lowHealth.value = !!props.combat?.active && hp > 0 && maxHp > 0 && hp / maxHp <= LOW_HEALTH_RATIO
}

watch(() => [arenaPlaying.value, props.combat?.player?.hp, props.combat?.active], refreshLowHealth, { immediate: true })

function tooltipFor(entityId: string): Record<string, unknown> | null {
  const c = props.combat
  if (!c) return null
  if (entityId === 'PLAYER') {
    const sheet = props.playerSheet
    return {
      id: 'PLAYER',
      entity_type: 'NPC',
      name: sheet?.name ? `You (${sheet.name})` : c.player.name,
      description: sheet?.description || 'Your character in this adventure.',
      teaser: sheet?.teaser || '',
      image_url: c.player.image_url || sheet?.profile_image || null,
      hp: asInt(c.player.hp),
      max_hp: asInt(c.player.max_hp),
      stamina: asInt(c.player.stamina),
      max_stamina: asInt(c.player.max_stamina),
      mana: asInt(c.player.mana),
      max_mana: asInt(c.player.max_mana),
      inventory: sheet?.inventory ?? [],
    }
  }
  const companion = c.party?.find((m) => m.id === entityId)
  const npc = companion ?? enemies.value.find((e) => e.id === entityId)
  if (!npc) return null
  const base = (props.npcMetadata?.[npc.id] || props.npcMetadata?.[npc.name] || {}) as Record<string, unknown>
  const fallback = companion ? 'Your companion, fighting at your side.' : 'A dangerous opponent in this fight.'
  return {
    ...base,
    id: npc.id,
    name: npc.name,
    entity_type: 'NPC',
    image_url: npc.image_url || base.image_url || null,
    description: (base.description as string) || fallback,
    hp: npc.hp,
    max_hp: npc.max_hp,
    stamina: asInt(npc.stamina),
    max_stamina: asInt(npc.max_stamina),
    mana: asInt(npc.mana),
    max_mana: asInt(npc.max_mana),
    inventory: npc.inventory ?? [],
  }
}

function onArenaHover(entityId: string | null, event: MouseEvent | null): void {
  if (isLootPhase.value || isFinished.value) {
    emit('entityLeave')
    return
  }
  const entity = entityId ? tooltipFor(entityId) : null
  if (entity && event) {
    emit('entityHover', entity, event)
    return
  }
  emit('entityLeave')
}

function onMotionChange(event: MediaQueryListEvent): void {
  prefersReducedMotion.value = event.matches
}

onMounted(() => {
  motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)')
  prefersReducedMotion.value = motionQuery.matches
  motionQuery.addEventListener('change', onMotionChange)
  document.addEventListener('fullscreenchange', onFullscreenChange)
})

onBeforeUnmount(() => {
  motionQuery?.removeEventListener('change', onMotionChange)
  document.removeEventListener('fullscreenchange', onFullscreenChange)
  leaveBrowserFullscreen()
  audioDuck.value = 1
})
</script>

<template>
  <Teleport to="body">
    <Transition name="fight-fade">
      <div
        v-if="isRendered && combat"
        ref="panel"
        class="tw-skin tw-combat fixed inset-0 z-[110] flex flex-col overflow-hidden"
        :data-skin="activeSkin"
        :style="[skinStyle, { pointerEvents: 'auto' }]"
        role="dialog"
        aria-modal="true"
        aria-label="Combat"
        @pointerdown.passive="audioService.unlock()"
      >
        <header class="tw-combat-header relative shrink-0 px-4 sm:px-6 py-3 border-b flex flex-wrap items-center gap-x-4 gap-y-2" :class="{ 'is-compact': isCompact }">
          <!-- Takes the focus on opening, so a key still pressed for the chat triggers no attack. -->
          <h2 tabindex="-1" data-autofocus class="tw-combat-title outline-none text-sm sm:text-base font-black flex items-center gap-2">
            <i class="ra ra-crossed-swords"></i> <span :class="{ 'sr-only': isCompact }">Battle</span>
          </h2>
          <span class="tw-combat-pill">
            <span class="opacity-70">Round</span>
            <span>{{ turnOrder?.round ?? combat.round }}</span>
          </span>
          <span
            class="tw-combat-pill tw-combat-turn"
            :class="isPlayerTurn && !isResolving ? 'tw-combat-pill--player' : 'tw-combat-pill--enemy'"
          >{{ turnLabel }}</span>
          <div class="flex-1"></div>
          <CombatAudioToggles />
          <button
            type="button"
            class="tw-dialog-icon-button tw-combat-toggle gap-1.5 px-2.5 py-1 text-xs font-bold"
            :aria-pressed="fast"
            aria-label="Fast"
            title="Speed up battle animations"
            @click="toggleFast"
          >
            <FastForward class="w-3.5 h-3.5" /> <span v-if="!isCompact">Fast</span>
          </button>
          <button
            v-if="isCompact"
            type="button"
            class="tw-dialog-icon-button tw-combat-toggle w-7 h-7"
            aria-label="Battle log"
            :aria-expanded="logOpen"
            :aria-pressed="logOpen"
            @click="logOpen = !logOpen"
          >
            <ScrollText class="w-3.5 h-3.5" />
          </button>
          <button
            v-if="canUseBrowserFullscreen"
            type="button"
            class="tw-dialog-icon-button tw-combat-toggle w-7 h-7"
            :title="isBrowserFullscreen ? 'Exit fullscreen' : 'Fullscreen (hide browser bars)'"
            :aria-label="isBrowserFullscreen ? 'Exit fullscreen' : 'Enter fullscreen'"
            :aria-pressed="isBrowserFullscreen"
            @click="toggleBrowserFullscreen"
          >
            <Minimize2 v-if="isBrowserFullscreen" class="w-3.5 h-3.5" />
            <Maximize2 v-else class="w-3.5 h-3.5" />
          </button>
        </header>

        <div class="relative flex-1 min-h-0 grid gap-3" :class="isCompact ? 'grid-cols-1 grid-rows-1 p-1' : 'grid-cols-1 md:grid-cols-[1fr_340px] p-2 sm:p-4'">
          <div
            class="tw-combat-stage relative overflow-hidden flex flex-col"
            :class="{ 'min-h-0 is-compact': isCompact, 'min-h-[420px]': !isCompact, [`is-${outcomeKind}`]: outcomeShown, 'is-low-health': lowHealth }"
          >
            <!-- The current scene sets the stage behind the cards. -->
            <div
              v-if="sceneBackground"
              class="tw-combat-backdrop absolute inset-0 bg-cover bg-center scale-105 blur-[2px] opacity-60"
              :style="{ backgroundImage: sceneBackground }"
              aria-hidden="true"
            ></div>
            <div class="absolute inset-0 bg-gradient-to-b from-black/40 via-black/10 to-black/70" aria-hidden="true"></div>
            <!-- Mood of the stage: danger at low health, gold on victory, blood on defeat. -->
            <div class="tw-combat-vignette absolute inset-0 pointer-events-none" aria-hidden="true"></div>

            <!-- Acting order of this round; clicking an enemy portrait picks it as target. -->
            <div class="tw-combat-order relative shrink-0 flex justify-center px-3 pt-3">
              <InitiativeTrack
                v-if="turnOrder"
                :combat="combat"
                :turn-order="turnOrder"
                :selected-target-id="selectedTargetId"
                :player-image="playerSheet?.profile_image ?? null"
                @select="selectTarget"
              />
            </div>

            <div class="relative flex-1" :class="isCompact ? 'min-h-0 min-w-0' : 'min-h-[220px]'">
              <CombatArena
                :combat="combat"
                :selected-target-id="selectedTargetId"
                :fast="fast"
                :reduced-motion="prefersReducedMotion"
                @select-target="selectTarget"
                @revealed="onRevealed"
                @playing="arenaPlaying = $event"
                @hover="onArenaHover"
              />
              <p v-if="combat.active && fighterCount > 1 && !isCompact" class="absolute bottom-1 inset-x-0 text-center text-[11px] opacity-70 pointer-events-none">
                Click a card in the enemy stack or a portrait in the initiative order to choose your target.
              </p>

              <!-- Floats over the stage so it never moves the panels below. -->
              <Transition name="fight-status">
                <div v-if="evaluating" class="absolute bottom-7 inset-x-0 z-10 flex justify-center pointer-events-none" role="status">
                  <span class="tw-combat-pill tw-combat-eyebrow animate-pulse">
                    <i class="ra ra-hourglass animate-spin"></i> The Game Master is resolving the turn...
                  </span>
                </div>
              </Transition>

              <Transition name="tw-combat-outcome">
                <div v-if="outcomeShown" class="tw-combat-outcome" :class="`is-${outcomeKind}`" role="status">
                  <div class="tw-combat-outcome-title">{{ OUTCOME_TITLES[outcomeKind] }}</div>
                  <p class="tw-combat-outcome-note">{{ combat.status_note || 'The fight is over.' }}</p>
                  <p v-if="isLootPhase" class="tw-combat-eyebrow">Claim your spoils to continue</p>
                  <button
                    v-else
                    class="tw-dialog-button !px-8 !py-2"
                    :disabled="evaluating"
                    @click="finishFight"
                  >Continue</button>
                </div>
              </Transition>
            </div>

            <!-- Abilities are dealt like a hand of cards below the combatants. -->
            <CombatAbilityHand
              v-if="!outcomeShown"
              class="relative shrink-0"
              :combat="combat"
              :player-sheet="playerSheet"
              :locked="actionsLocked"
              :target-id="selectedTargetId"
              :target-name="selectedTarget?.name ?? null"
              @attack="(weaponId) => emit('attack', selectedTargetId, weaponId)"
              @special="(id) => emit('special', id, selectedTargetId)"
              @mark="(lift) => emit('mark', lift ? null : selectedTargetId)"
              @hover="(entity, event) => emit('entityHover', entity, event)"
              @leave="emit('entityLeave')"
            />
          </div>

          <div
            v-if="!isCompact || logOpen"
            class="flex flex-col gap-3 min-h-0"
            :class="isCompact ? 'tw-combat-log-sheet absolute inset-1 z-30 p-2' : 'max-h-[40vh] md:max-h-none'"
          >
            <CombatBystanders
              v-if="combat.active && bystanders.length > 0"
              :bystanders="bystanders"
              :selected-target-id="selectedTargetId"
              @select="selectTarget"
              @hover="onBystanderHover"
              @leave="emit('entityLeave')"
            />
            <CombatLogPanel class="flex-1" :entries="visibleLogs" :total="logs.length" />
          </div>
        </div>

        <footer v-if="!outcomeShown || isDebug" class="tw-combat-footer relative shrink-0 border-t" :class="isCompact ? 'px-2 py-1.5 space-y-1.5' : 'p-3 sm:px-4 space-y-3'">
          <div v-if="isDebug" class="flex items-center gap-2 border-b border-rose-500/20" :class="isCompact ? 'pb-1' : 'pb-2'">
            <span class="text-[10px] font-black text-rose-400 uppercase tracking-widest mr-1">Debug</span>
            <button class="px-3 py-1 rounded bg-rose-900/40 border border-rose-500/30 text-rose-200 text-xs font-bold hover:bg-rose-800/60" @click="emit('debugWin')">Win fight</button>
            <button class="px-3 py-1 rounded bg-slate-800 border border-slate-600 text-slate-300 text-xs font-bold hover:bg-slate-700" @click="emit('debugLoose')">Lose fight</button>
          </div>

          <CombatItemTray
            v-if="!outcomeShown"
            :combat="combat"
            :player-sheet="playerSheet"
            :consumables="consumables"
            :locked="actionsLocked"
            @consume="(name) => emit('consume', name)"
            @rest="emit('rest')"
            @run="emit('run')"
            @hover="(entity, event) => emit('entityHover', entity, event)"
            @leave="emit('entityLeave')"
          />
        </footer>

        <!-- Centered Victory Loot Dialog Overlay -->
        <CombatLootDialog
          :open="isLootPhase && !isResolving"
          :items="lootItems"
          :evaluating="evaluating"
          @take="(item) => emit('lootTake', item)"
          @leave="(item) => emit('lootLeave', item)"
          @take-all="emit('lootTakeAll')"
          @done="emit('lootDone')"
          @entity-hover="(item, event) => emit('entityHover', item, event)"
          @entity-leave="emit('entityLeave')"
        />
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
/* The battle screen closes in on the stage when a fight opens. */
.fight-fade-enter-active {
  transition: opacity 0.35s ease;
}

.fight-fade-leave-active {
  transition: opacity 0.25s ease;
}

.fight-fade-enter-active .tw-combat-stage {
  transition: transform 0.5s cubic-bezier(0.2, 0.9, 0.3, 1);
}

.fight-fade-enter-from,
.fight-fade-leave-to,
.fight-status-enter-from,
.fight-status-leave-to {
  opacity: 0;
}

.fight-status-enter-active,
.fight-status-leave-active {
  transition: opacity 0.2s ease;
}

.fight-fade-enter-from .tw-combat-stage {
  transform: scale(1.06);
}

@media (prefers-reduced-motion: reduce) {
  .fight-fade-enter-active .tw-combat-stage {
    transition: none;
  }
}
</style>
