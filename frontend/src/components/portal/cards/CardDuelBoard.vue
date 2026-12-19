<script setup lang="ts">
import { computed, ref } from 'vue'
import { Flame, Flag, Heart, RotateCcw, Send, Shield, Sparkles, Star, Swords } from 'lucide-vue-next'
import type {
  CardDefinition,
  DuelAction,
  DuelView,
  FighterInstance,
  RolledDie,
} from '@/types/cards'
import { useConfirm } from '@/composables/useDialogs'
import DiceBadge from '@/components/game/immersive/dice/DiceBadge.vue'

const props = defineProps<{
  duel: DuelView
  busy: boolean
}>()

const emit = defineEmits<{
  (e: 'action', action: DuelAction): void
  (e: 'remark', message: string): void
}>()

const confirm = useConfirm()

const selectedHandIndex = ref<number | null>(null)
const selectedDieIndex = ref<number | null>(null)
const starChoice = ref<number>(6)
const remarkInput = ref('')

const match = computed(() => props.duel.match)
const isMyTurn = computed(
  () => match.value.phase === 'main' && match.value.active_side === 'player',
)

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
    isMyTurn.value &&
    selectedDie.value !== null &&
    !selectedDie.value.assigned_to &&
    match.value.you.ember >= 1 &&
    (!match.value.you.reroll_used || match.value.you.extra_rerolls > 0),
)

const starValueOptions = computed(() => {
  const sides = selectedDie.value?.sides || 6
  return Array.from({ length: sides }, (_, idx) => idx + 1)
})

function clearSelection(): void {
  selectedHandIndex.value = null
  selectedDieIndex.value = null
}

function selectHandCard(idx: number, card: CardDefinition): void {
  if (!isMyTurn.value || props.busy || card.cost > match.value.you.ember) return
  selectedDieIndex.value = null
  if (card.kind !== 'FIGHTER') {
    emit('action', { kind: 'play_card', hand_index: idx })
    clearSelection()
    return
  }
  selectedHandIndex.value = selectedHandIndex.value === idx ? null : idx
}

function selectDie(idx: number, die: RolledDie): void {
  if (!isMyTurn.value || props.busy || die.assigned_to) return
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

function fighterAbilities(fighter: FighterInstance): Array<{ index: number; label: string }> {
  const card = match.value.card_catalog[fighter.card_id]
  if (!card) return []
  return card.abilities
    .map((ab, index) => ({ ab, index }))
    .filter((entry) => entry.ab.trigger === 'ON_DIE_ASSIGNED')
    .map((entry) => ({
      index: entry.index,
      label: entry.ab.die_min
        ? `Die ${entry.ab.die_min}+ → ${entry.ab.effect.toLowerCase()} ${entry.ab.amount}`
        : `Ability → ${entry.ab.effect.toLowerCase()} ${entry.ab.amount}`,
    }))
}

function onPlayerPathClick(pathIdx: number): void {
  if (!isMyTurn.value || props.busy) return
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

function triggerAbility(fighter: FighterInstance, abilityIndex: number): void {
  if (selectedDie.value === null || selectedDieIndex.value === null || props.busy) return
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
  if (selectedDieIndex.value === null || props.busy) return
  emit('action', { kind: 'trade_die_ember', die_index: selectedDieIndex.value })
  clearSelection()
}

function rerollDie(): void {
  if (selectedDieIndex.value === null || !canReroll.value || props.busy) return
  emit('action', { kind: 'reroll_die', die_index: selectedDieIndex.value })
  clearSelection()
}

function endTurn(): void {
  if (!isMyTurn.value || props.busy) return
  clearSelection()
  emit('action', { kind: 'end_turn' })
}

async function concede(): Promise<void> {
  if (match.value.phase === 'finished' || props.busy) return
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

function pathLabel(idx: number): string {
  return idx === 0 ? 'Left path' : idx === 1 ? 'Middle path' : 'Right path'
}

function formatKw(raw: string): string {
  const [k, v] = raw.split(':', 2)
  const word = k.charAt(0) + k.slice(1).toLowerCase()
  return v ? `${word} ${v}` : word
}
</script>

<template>
  <div class="grid grid-cols-1 xl:grid-cols-12 gap-4 min-h-0 flex-1">
    <!-- Board -->
    <div class="xl:col-span-9 flex flex-col gap-3 min-w-0">
      <!-- Opponent header -->
      <div class="rounded-xl border border-amber-200/15 bg-slate-900/80 p-3 flex flex-wrap items-center justify-between gap-3">
        <div class="flex items-center gap-3 min-w-0 flex-1">
          <div class="w-12 h-12 rounded-xl overflow-hidden border border-amber-300/30 bg-slate-800 shrink-0 flex items-center justify-center">
            <img
              v-if="duel.opponent_portrait"
              :src="duel.opponent_portrait"
              :alt="duel.opponent_name"
              class="w-full h-full object-cover"
            />
            <Sparkles v-else class="w-5 h-5 text-amber-300/70" />
          </div>
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-2">
              <span class="font-fantasy font-bold text-white truncate">{{ duel.opponent_name }}</span>
              <span class="text-xs text-slate-400">({{ duel.opponent_deck_name }})</span>
            </div>
            <p v-if="duel.latest_banter" class="text-xs text-amber-200/90 italic truncate">
              &ldquo;{{ duel.latest_banter }}&rdquo;
            </p>
          </div>
        </div>
        <div class="flex items-center gap-3 text-sm font-semibold shrink-0">
          <span class="inline-flex items-center gap-1 text-rose-300">
            <Heart class="w-4 h-4" /> {{ match.opponent.vitality }}/{{ match.opponent.max_vitality }}
          </span>
          <span class="inline-flex items-center gap-1 text-amber-300">
            <Flame class="w-4 h-4" /> {{ match.opponent.ember }}
          </span>
          <span class="text-xs text-slate-400">
            Hand {{ match.opponent.hand_count }} &middot; Deck {{ match.opponent.deck_count }}
          </span>
        </div>
      </div>

      <!-- Opponent seals -->
      <div v-if="match.opponent.seals.length" class="flex flex-wrap gap-2 px-1">
        <span
          v-for="seal in match.opponent.seals"
          :key="seal.uid"
          class="text-xs px-2 py-0.5 rounded-md border border-indigo-400/30 bg-indigo-500/10 text-indigo-200"
        >
          {{ seal.name }} ({{ seal.remaining_turns ? `${seal.remaining_turns}t` : 'Perm' }})
        </span>
      </div>

      <!-- Three facing paths -->
      <div class="grid grid-cols-3 gap-2 sm:gap-3">
        <div
          v-for="pathIdx in [0, 1, 2]"
          :key="`col-${pathIdx}`"
          class="flex flex-col gap-2"
        >
          <!-- Opponent path -->
          <div class="rounded-xl border border-slate-700/70 bg-slate-950/60 p-2 min-h-[112px] flex flex-col justify-between">
            <div class="text-[11px] uppercase text-slate-500">{{ pathLabel(pathIdx) }}</div>
            <template v-if="match.opponent.paths[pathIdx]">
              <div class="space-y-1">
                <div class="text-xs font-bold text-slate-100 truncate">
                  {{ match.opponent.paths[pathIdx]?.name }}
                </div>
                <div class="flex flex-wrap gap-1">
                  <span
                    v-for="kw in match.opponent.paths[pathIdx]?.keywords"
                    :key="kw"
                    class="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-sky-300"
                  >
                    {{ formatKw(kw) }}
                  </span>
                </div>
                <div class="flex items-center gap-3 text-xs font-semibold pt-1">
                  <span class="inline-flex items-center gap-0.5 text-amber-300">
                    <Swords class="w-3.5 h-3.5" />
                    {{ (match.opponent.paths[pathIdx]?.might || 0) + (match.opponent.paths[pathIdx]?.might_bonus || 0) }}
                  </span>
                  <span class="inline-flex items-center gap-0.5 text-sky-300">
                    <Shield class="w-3.5 h-3.5" />
                    {{ match.opponent.paths[pathIdx]?.endurance }}
                  </span>
                </div>
              </div>
            </template>
            <div v-else class="text-xs text-slate-600 text-center my-auto">Empty</div>
          </div>

          <!-- Player path -->
          <button
            type="button"
            class="rounded-xl border p-2 min-h-[126px] flex flex-col justify-between text-left transition-all"
            :class="[
              selectedHandCard?.kind === 'FIGHTER' && !match.you.paths[pathIdx]
                ? 'border-emerald-400 bg-emerald-500/10 hover:bg-emerald-500/20 cursor-pointer'
                : selectedDie && match.you.paths[pathIdx] && canFighterAttack(match.you.paths[pathIdx])
                  ? 'border-amber-400 bg-amber-500/10 hover:bg-amber-500/20 cursor-pointer'
                  : 'border-slate-700/70 bg-slate-900/70',
            ]"
            @click="onPlayerPathClick(pathIdx)"
          >
            <template v-if="match.you.paths[pathIdx]">
              <div class="space-y-1 w-full">
                <div class="flex items-center justify-between gap-1">
                  <span class="text-xs font-bold text-white truncate">
                    {{ match.you.paths[pathIdx]?.name }}
                  </span>
                  <span
                    v-if="match.you.paths[pathIdx]?.attack_die_index !== null"
                    class="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 font-semibold shrink-0"
                  >
                    Attacking
                  </span>
                </div>
                <div class="flex flex-wrap gap-1">
                  <span
                    v-for="kw in match.you.paths[pathIdx]?.keywords"
                    :key="kw"
                    class="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-sky-300"
                  >
                    {{ formatKw(kw) }}
                  </span>
                </div>
                <div class="flex items-center gap-3 text-xs font-semibold pt-1">
                  <span class="inline-flex items-center gap-0.5 text-amber-300">
                    <Swords class="w-3.5 h-3.5" />
                    {{ (match.you.paths[pathIdx]?.might || 0) + (match.you.paths[pathIdx]?.might_bonus || 0) }}
                  </span>
                  <span class="inline-flex items-center gap-0.5 text-sky-300">
                    <Shield class="w-3.5 h-3.5" />
                    {{ match.you.paths[pathIdx]?.endurance }}
                  </span>
                </div>
                <div
                  v-if="selectedDie && match.you.paths[pathIdx]"
                  class="flex flex-wrap gap-1 pt-1"
                >
                  <button
                    v-for="ab in fighterAbilities(match.you.paths[pathIdx]!)"
                    :key="ab.index"
                    type="button"
                    class="text-[10px] px-1.5 py-0.5 rounded border border-violet-400/50 bg-violet-500/20 text-violet-200 hover:bg-violet-500/35"
                    @click.stop="triggerAbility(match.you.paths[pathIdx]!, ab.index)"
                  >
                    {{ ab.label }}
                  </button>
                </div>
              </div>
            </template>
            <div v-else class="text-xs text-slate-500 text-center my-auto w-full">
              {{ selectedHandCard?.kind === 'FIGHTER' ? 'Click to summon here' : 'Empty path' }}
            </div>
          </button>
        </div>
      </div>

      <!-- Player seals & status -->
      <div v-if="match.you.seals.length" class="flex flex-wrap gap-2 px-1">
        <span
          v-for="seal in match.you.seals"
          :key="seal.uid"
          class="text-xs px-2 py-0.5 rounded-md border border-emerald-400/30 bg-emerald-500/10 text-emerald-200"
        >
          {{ seal.name }} ({{ seal.remaining_turns ? `${seal.remaining_turns}t` : 'Perm' }})
        </span>
      </div>

      <!-- Dice bar & turn controls -->
      <div class="rounded-xl border border-slate-700/80 bg-slate-900/90 p-3 flex flex-wrap items-center justify-between gap-3">
        <div class="flex flex-wrap items-center gap-2">
          <div class="text-xs font-semibold text-slate-400 mr-1">
            Round {{ match.round_number }} &middot;
            <span class="text-rose-300"><Heart class="inline w-3.5 h-3.5 mr-0.5" />{{ match.you.vitality }}/{{ match.you.max_vitality }}</span> &middot;
            <span class="text-amber-300"><Flame class="inline w-3.5 h-3.5 mr-0.5" />{{ match.you.ember }}</span>
          </div>
          <button
            v-for="(die, idx) in match.you.rolled_dice"
            :key="`${die.die_id}-${idx}`"
            type="button"
            class="rounded-lg p-1 border transition-all flex items-center gap-1"
            :class="[
              die.assigned_to ? 'opacity-35 border-slate-800 cursor-default' : 'cursor-pointer',
              selectedDieIndex === idx
                ? 'border-amber-400 bg-amber-500/20 scale-105'
                : 'border-slate-700 bg-slate-950/60 hover:border-amber-300/60',
            ]"
            :disabled="Boolean(die.assigned_to) || !isMyTurn || busy"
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
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <template v-if="selectedDie">
            <select
              v-if="selectedDie.is_star"
              v-model.number="starChoice"
              aria-label="Choose Star die value"
              class="rounded-md border border-amber-300/50 bg-slate-950 px-2 py-1 text-xs text-amber-200"
            >
              <option v-for="v in starValueOptions" :key="v" :value="v">Star = {{ v }}</option>
            </select>
            <button
              type="button"
              class="rounded-md border border-amber-400/40 bg-amber-500/15 px-2.5 py-1.5 text-xs font-semibold text-amber-200 hover:bg-amber-500/25"
              @click="tradeDieForEmber"
            >
              +1 Ember
            </button>
            <button
              type="button"
              class="inline-flex items-center gap-1 rounded-md border border-sky-400/40 bg-sky-500/15 px-2.5 py-1.5 text-xs font-semibold text-sky-200 hover:bg-sky-500/25 disabled:opacity-40"
              :disabled="!canReroll"
              @click="rerollDie"
            >
              <RotateCcw class="w-3.5 h-3.5" /> Reroll (1)
            </button>
          </template>
          <button
            type="button"
            class="inline-flex items-center gap-1 rounded-md border border-rose-400/30 bg-rose-500/10 px-2.5 py-1.5 text-xs font-semibold text-rose-200 hover:bg-rose-500/20 disabled:opacity-40"
            :disabled="match.phase === 'finished' || busy"
            @click="concede"
          >
            <Flag class="w-3.5 h-3.5" /> Concede
          </button>
          <button
            type="button"
            class="rounded-md bg-amber-500 px-3.5 py-1.5 text-xs font-bold text-slate-950 hover:bg-amber-400 disabled:opacity-40"
            :disabled="!isMyTurn || busy"
            @click="endTurn"
          >
            End Turn
          </button>
        </div>
      </div>

      <!-- Player hand -->
      <div class="flex gap-2 overflow-x-auto pb-1">
        <button
          v-for="(card, idx) in match.you.hand"
          :key="`${card.id}-${idx}`"
          type="button"
          class="min-w-[148px] max-w-[172px] shrink-0 rounded-xl border p-2.5 text-left transition-all flex flex-col gap-1.5"
          :class="[
            selectedHandIndex === idx
              ? 'border-emerald-400 bg-emerald-500/15 -translate-y-1'
              : isMyTurn && card.cost <= match.you.ember
                ? 'border-amber-300/50 bg-slate-900 hover:border-amber-300 hover:-translate-y-0.5 cursor-pointer'
                : 'border-slate-800 bg-slate-950/70 opacity-60 cursor-not-allowed',
          ]"
          :disabled="!isMyTurn || card.cost > match.you.ember || busy"
          @click="selectHandCard(idx, card)"
        >
          <div class="flex items-start justify-between gap-1">
            <span class="text-xs font-bold text-white leading-tight truncate">{{ card.name }}</span>
            <span class="inline-flex items-center gap-0.5 rounded bg-amber-500/20 px-1.5 py-0.5 text-[11px] font-bold text-amber-300 shrink-0">
              <Flame class="w-3 h-3" />{{ card.cost }}
            </span>
          </div>
          <p class="text-[11px] text-slate-300 leading-snug line-clamp-3 flex-1">
            {{ card.rules_text }}
          </p>
          <div class="flex items-center justify-between text-[11px] pt-1 border-t border-white/10">
            <span class="text-slate-400">{{ card.kind }}</span>
            <span v-if="card.kind === 'FIGHTER'" class="font-semibold text-slate-100">
              {{ card.might }} / {{ card.endurance }}
            </span>
          </div>
        </button>
      </div>
    </div>

    <!-- Right match log & remark box -->
    <div class="xl:col-span-3 rounded-xl border border-slate-700/80 bg-slate-950/80 p-3 flex flex-col min-h-[260px] max-h-[620px]">
      <div class="text-xs font-bold uppercase text-slate-400 mb-2">Match log</div>
      <div class="flex-1 overflow-y-auto space-y-1.5 pr-1 text-xs">
        <div
          v-for="(entry, idx) in match.log"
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
          <span>{{ entry.text }}</span>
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
    </div>
  </div>
</template>
