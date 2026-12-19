<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, ref, watch } from 'vue'
import { Flame, Flag, Info, RotateCcw, Send, Star, Trophy, Volume2 } from 'lucide-vue-next'
import type {
  CardDefinition,
  DuelAction,
  DuelSide,
  DuelView,
  FighterInstance,
  RolledDie,
} from '@/types/cards'
import { useConfirm } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import { audioService } from '@/services/audioService'
import { configState } from '@/store/config'
import { parseBanterDisplay } from '@/utils/banterDisplay'
import { describeKeyword } from '@/utils/cardGlossary'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'
import DiceBadge from '@/components/game/immersive/dice/DiceBadge.vue'
import DuelCardDetailModal from './DuelCardDetailModal.vue'
import type { TalewyrdFighterData } from './arena/types'

const TalewyrdArena = defineAsyncComponent(() => import('./arena/TalewyrdArena.vue'))

const LOW_VITALITY_RATIO = 0.25

const RARITY_HAND_BORDER: Record<CardDefinition['rarity'], string> = {
  COMMON: 'border border-slate-500/60 hover:border-slate-300/80',
  UNCOMMON: 'border-2 border-sky-400/75 ring-1 ring-inset ring-sky-300/25 hover:border-sky-300',
  RARE: 'border-2 border-violet-400/85 ring-1 ring-inset ring-violet-300/35 hover:border-violet-300',
  LEGENDARY:
    'border-2 border-amber-400 ring-2 ring-inset ring-amber-300/45 shadow-lg shadow-amber-500/20 hover:border-amber-200',
}

function innerRarityFrame(rarity: CardDefinition['rarity']): string {
  if (rarity === 'LEGENDARY') return 'border-amber-300/45'
  if (rarity === 'RARE') return 'border-violet-300/30'
  return ''
}

const props = defineProps<{
  duel: DuelView
  busy: boolean
  fast?: boolean
  autoTts?: boolean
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
const toast = useToast()

const arenaPlaying = ref(false)
const revealedCount = ref(0)
const selectedHandIndex = ref<number | null>(null)
const selectedDieIndex = ref<number | null>(null)
const starChoice = ref<number>(6)
const remarkInput = ref('')
const logScroller = ref<HTMLElement | null>(null)
const hoverInfo = ref<{ fighter: TalewyrdFighterData; x: number; y: number } | null>(null)
const inspected = ref<{ card: CardDefinition; fighter: FighterInstance | null } | null>(null)

const match = computed(() => props.duel.match)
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

const visibleLogs = computed(() => match.value.log.slice(0, revealedCount.value))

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

const hoverKeywords = computed(() => {
  if (!hoverInfo.value || !hoverCardDef.value) return []
  const merged = [...hoverCardDef.value.keywords, ...hoverInfo.value.fighter.keywords]
  const seen = new Set<string>()
  const unique: string[] = []
  for (const raw of merged) {
    const key = raw.trim().toUpperCase()
    if (!key || seen.has(key)) continue
    seen.add(key)
    unique.push(raw)
  }
  return unique.map((kw) => describeKeyword(kw))
})

watch(
  () => visibleLogs.value.length,
  async () => {
    await nextTick()
    if (logScroller.value) {
      logScroller.value.scrollTop = logScroller.value.scrollHeight
    }
  },
)

function onPlaying(val: boolean): void {
  arenaPlaying.value = val
  emit('playing', val)
}

function cardArtUrl(raw: string | null | undefined): string | null {
  return raw && hasRenderableImagePath(raw) ? getImageUrl(raw) : null
}

function speakBanterLine(rawText: string): void {
  if (!configState.isTtsEnabled) {
    toast.info('Speech (TTS) is disabled in Admin console → Speech.')
    return
  }
  audioService.unlock()
  const voice = props.duel.opponent_voice || undefined
  const speaker = props.duel.opponent_name
  void audioService.speak(rawText, {
    speaker,
    voiceOverride: voice,
    npcMetadata: voice ? { [speaker]: { name: speaker, voice } } : undefined,
    interruptCurrent: true,
  })
}

function clearSelection(): void {
  selectedHandIndex.value = null
  selectedDieIndex.value = null
}

function selectHandCard(idx: number, card: CardDefinition): void {
  if (locked.value || card.cost > match.value.you.ember) return
  selectedDieIndex.value = null
  if (card.kind !== 'FIGHTER') {
    emit('action', { kind: 'play_card', hand_index: idx })
    clearSelection()
    return
  }
  selectedHandIndex.value = selectedHandIndex.value === idx ? null : idx
}

function selectDie(idx: number, die: RolledDie): void {
  if (locked.value || die.assigned_to) return
  selectedHandIndex.value = null
  if (selectedDieIndex.value === idx) {
    selectedDieIndex.value = null
    return
  }
  selectedDieIndex.value = idx
  starChoice.value = die.sides
}

function canFighterAttack(fighter: FighterInstance | null): boolean {
  if (!fighter || fighter.attack_die_index !== null) return false
  return (
    fighter.played_on_round < match.value.round_number ||
    fighter.keywords.some((k) => k.startsWith('SWIFT'))
  )
}

function onArenaPathClick(side: DuelSide, pathIdx: number): void {
  if (side !== 'player' || locked.value) return
  const slot = match.value.you.paths[pathIdx]
  if (selectedHandCard.value?.kind === 'FIGHTER' && selectedHandIndex.value !== null && !slot) {
    emit('action', { kind: 'play_card', hand_index: selectedHandIndex.value, path: pathIdx })
    clearSelection()
    return
  }
  if (selectedDie.value && selectedDieIndex.value !== null && slot && canFighterAttack(slot)) {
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

function inspectHandCard(card: CardDefinition): void {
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

function submitRemark(): void {
  const text = remarkInput.value.trim()
  if (!text || props.busy) return
  remarkInput.value = ''
  emit('remark', text)
}
</script>

<template>
  <div class="relative flex-1 min-h-0 grid grid-cols-1 md:grid-cols-[1fr_340px] gap-3">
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
          :reduced-motion="reducedMotion"
          @path-click="onArenaPathClick"
          @revealed="revealedCount = $event"
          @playing="onPlaying"
          @hover="onArenaHover"
          @inspect="inspectFighter"
        />

        <!-- Helper hint -->
        <p
          v-if="selectedHandCard?.kind === 'FIGHTER'"
          class="absolute bottom-2 inset-x-0 text-center text-xs font-semibold text-emerald-300 pointer-events-none"
        >
          Click a glowing empty path slot on your side to summon {{ selectedHandCard.name }}.
        </p>
        <p
          v-else-if="selectedDie"
          class="absolute bottom-2 inset-x-0 text-center text-xs font-semibold text-amber-300 pointer-events-none"
        >
          Click a glowing fighter to assign this die to attack, or choose an action below.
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
        <div class="flex flex-wrap items-center gap-1.5">
          <button
            v-for="(die, idx) in match.you.rolled_dice"
            :key="`${die.die_id}-${idx}`"
            type="button"
            class="rounded-lg p-1 border transition-all flex items-center gap-1"
            :class="[
              die.assigned_to ? 'opacity-30 border-slate-800 cursor-default' : 'cursor-pointer',
              selectedDieIndex === idx
                ? 'border-amber-400 bg-amber-500/20 scale-105'
                : 'border-slate-700 bg-slate-900 hover:border-amber-300/60',
            ]"
            :disabled="Boolean(die.assigned_to) || locked"
            @click="selectDie(idx, die)"
          >
            <span
              v-if="die.is_star"
              class="inline-flex items-center justify-center w-9 h-9 rounded-md bg-amber-400/20 border border-amber-300/60 text-amber-200"
              :aria-label="`Star joker die d${die.sides}`"
            >
              <Star class="w-5 h-5" />
            </span>
            <DiceBadge
              v-else
              :value="typeof die.raw_value === 'number' ? die.raw_value : 1"
              :sides="die.sides"
              :is-crit="die.raw_value === die.sides"
              :is-fumble="die.raw_value === 1"
              still
            />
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
              class="rounded-md border border-violet-400/45 bg-violet-500/15 px-2 py-1 text-xs font-semibold text-violet-200 hover:bg-violet-500/30"
              @click="triggerAbility(item.fighter, item.abilityIndex)"
            >
              {{ item.label }}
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
      <div class="relative shrink-0 bg-slate-950/95 border-t border-white/10 px-3 py-2 flex gap-2 overflow-x-auto">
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

    <!-- Right chronicle panel (CombatLogPanel layout) -->
    <aside class="rounded-xl border border-slate-700/80 bg-slate-950/85 p-3 flex flex-col min-h-[260px] max-h-full overflow-hidden">
      <div class="text-xs font-bold uppercase text-slate-400 mb-2">Chronicle</div>
      <div ref="logScroller" class="flex-1 overflow-y-auto space-y-1.5 pr-1 text-xs">
        <div
          v-for="(entry, idx) in visibleLogs"
          :key="idx"
          class="rounded-md px-2 py-1 leading-snug"
          :class="[
            entry.kind === 'banter'
              ? 'bg-amber-500/10 text-amber-200 italic border border-amber-300/20'
              : entry.kind === 'remark'
                ? 'bg-sky-500/10 text-sky-200 border border-sky-300/20'
                : 'text-slate-300 bg-white/5',
          ]"
        >
          <span class="text-slate-500 mr-1">R{{ entry.round_number }}</span>
          <template v-if="entry.kind === 'banter'">
            <span
              v-for="tag in parseBanterDisplay(entry.text).tags"
              :key="tag"
              class="inline-block mr-1 rounded px-1 py-0.5 text-[10px] not-italic bg-amber-400/15 text-amber-300/90 border border-amber-300/20"
            >
              {{ tag }}
            </span>
            <span>{{ parseBanterDisplay(entry.text).text }}</span>
            <button
              v-if="configState.isTtsEnabled"
              type="button"
              class="ml-1.5 inline-flex align-middle text-amber-300/75 hover:text-amber-200"
              aria-label="Speak opponent remark"
              @click="speakBanterLine(entry.text)"
            >
              <Volume2 class="w-3 h-3" />
            </button>
          </template>
          <span v-else>{{ entry.text }}</span>
        </div>
      </div>
      <form class="mt-2 flex gap-1.5" @submit.prevent="submitRemark">
        <input
          v-model="remarkInput"
          type="text"
          maxlength="240"
          placeholder="Say something to your opponent..."
          class="flex-1 min-w-0 rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-amber-400"
        />
        <button
          type="submit"
          class="rounded-md bg-slate-800 border border-slate-700 px-2.5 py-1.5 text-amber-300 hover:bg-slate-700 disabled:opacity-40"
          :disabled="!remarkInput.trim() || busy"
          aria-label="Send remark"
        >
          <Send class="w-3.5 h-3.5" />
        </button>
      </form>
    </aside>

    <!-- Floating card tooltip when hovering PixiJS fighters -->
    <Teleport to="body">
      <div
        v-if="hoverInfo && hoverCardDef"
        class="fixed z-[260] pointer-events-none w-[232px] aspect-[2/3] overflow-hidden rounded-xl bg-slate-950 shadow-2xl text-xs text-slate-200"
        :class="RARITY_HAND_BORDER[hoverCardDef.rarity]"
        :style="{ left: `${hoverInfo.x}px`, top: `${hoverInfo.y}px` }"
      >
        <img
          v-if="cardArtUrl(hoverCardDef.image_url)"
          :src="cardArtUrl(hoverCardDef.image_url)!"
          :alt="hoverInfo.fighter.name"
          class="absolute inset-0 w-full h-full object-cover object-top"
        />
        <span
          v-if="innerRarityFrame(hoverCardDef.rarity)"
          class="pointer-events-none absolute inset-1 rounded-lg border"
          :class="innerRarityFrame(hoverCardDef.rarity)"
          aria-hidden="true"
        />
        <div class="absolute inset-x-0 bottom-0 bg-gradient-to-t from-slate-950 via-slate-950/92 to-transparent px-3 pb-3 pt-20 space-y-1.5">
          <div class="font-bold text-white text-sm leading-tight">{{ hoverInfo.fighter.name }}</div>
          <div class="text-amber-300 font-semibold">
            Might {{ hoverInfo.fighter.might + hoverInfo.fighter.mightBonus }} &middot;
            Endurance {{ hoverInfo.fighter.endurance }}/{{ hoverInfo.fighter.maxEndurance }}
          </div>
          <div v-if="hoverKeywords.length > 0" class="space-y-1">
            <div
              v-for="kw in hoverKeywords"
              :key="`tip-kw-${kw.key}`"
              class="rounded border border-sky-400/35 bg-sky-500/15 px-1.5 py-0.5 text-[10px] leading-snug text-sky-100"
            >
              <span class="font-semibold text-sky-200">{{ kw.label }}:</span>
              {{ kw.description }}
            </div>
          </div>
          <p v-else class="text-[11px] text-slate-300 leading-snug line-clamp-3">
            {{ hoverCardDef.rules_text }}
          </p>
          <p class="text-[10px] text-slate-400 pt-1 border-t border-white/10">
            Click enemy or right-click any card for details
          </p>
        </div>
      </div>
    </Teleport>

    <DuelCardDetailModal
      :card="inspected?.card ?? null"
      :fighter="inspected?.fighter ?? null"
      @close="inspected = null"
    />
  </div>
</template>
