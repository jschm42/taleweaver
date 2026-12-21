<script setup lang="ts">
import { computed, h, type Component } from 'vue'
import { Flame, Sparkles, Swords } from 'lucide-vue-next'
import { tumbleTiming, type DiceRoll, type DieUse, type LoggedDice, type LoggedDie } from '@/utils/duelDice'
import MiniDie from '@/components/game/immersive/dice/MiniDie.vue'
import DuelDieFace from './DuelDieFace.vue'

/**
 * One side's roll beside its portrait, alike for both sides: a column, or a row on narrow
 * boards. Spent dice are dimmed and show their use. Only the player's dice can be chosen.
 */
const GAP = 6
const MAX_SLOT = 56
const DIE_PADDING = 10

const props = withDefaults(
  defineProps<{
    label: string
    dice: LoggedDice
    /** The space the board keeps free for the dice. */
    width: number
    height: number
    selectable?: boolean
    selectedIndex?: number | null
    sacrificed?: number[]
    /** The dice that can pay for the current move; null while none are asked for. */
    choosable?: number[] | null
    /** The dice that tumble right now. */
    rolling?: DiceRoll | null
  }>(),
  { selectable: false, selectedIndex: null, sacrificed: () => [], choosable: null, rolling: null },
)

const emit = defineEmits<{ select: [index: number] }>()

const BurningDie = () => h(MiniDie, { face: null, burning: true })

const USES: Record<DieUse, { icon: Component; label: string }> = {
  attack: { icon: Swords, label: 'Attack' },
  ability: { icon: Sparkles, label: 'Ability' },
  ember: { icon: Flame, label: 'Ember' },
  sacrifice: { icon: BurningDie, label: 'Sacrificed' },
}

const isRow = computed(() => props.width > props.height)

const slot = computed(() => {
  const count = Math.max(1, props.dice.dice.length)
  const along = (Math.max(props.width, props.height) - GAP * (count - 1)) / count
  return Math.floor(Math.min(MAX_SLOT, along, Math.min(props.width, props.height)))
})

const status = computed(() => {
  const { dice, turnOver } = props.dice
  if (dice.length === 0) return 'not rolled yet'
  const left = dice.filter((die) => !die.use).length
  return turnOver ? `last turn, ${left} unused` : `${left} of ${dice.length} left`
})

function canSelect(die: LoggedDie): boolean {
  return props.selectable && !die.use && !props.dice.turnOver
}

function useLabel(die: LoggedDie): string {
  if (!die.use) return ''
  const label = USES[die.use].label
  return die.star_value ? `${label} ${die.star_value}` : label
}

function stateClass(die: LoggedDie, index: number): Record<string, boolean> {
  const asked = props.choosable !== null
  const fits = Boolean(props.choosable?.includes(index))
  return {
    'is-rolling': tumbleTiming(props.rolling, index) !== null,
    'is-spent': Boolean(die.use) || props.dice.turnOver,
    'is-sacrificed': props.sacrificed.includes(index),
    'is-selected': props.selectedIndex === index,
    'is-choosable': asked && !die.use && fits,
    'is-unfit': asked && !die.use && !fits,
  }
}
</script>

<template>
  <div
    class="tw-duel-tray flex h-full w-full items-center justify-center"
    :class="isRow ? 'flex-row' : 'flex-col'"
    :style="{ '--duel-slot': `${slot}px`, '--duel-die': `${slot - DIE_PADDING}px`, gap: `${GAP}px` }"
    role="group"
    :aria-label="`${label}: ${status}`"
  >
    <component
      :is="canSelect(die) ? 'button' : 'span'"
      v-for="(die, index) in dice.dice"
      :key="index"
      :type="canSelect(die) ? 'button' : undefined"
      class="tw-duel-die relative flex items-center justify-center transition-colors"
      :class="stateClass(die, index)"
      :style="tumbleTiming(rolling, index) ?? undefined"
      :aria-pressed="canSelect(die) ? selectedIndex === index || sacrificed.includes(index) : undefined"
      @click="canSelect(die) && emit('select', index)"
    >
      <DuelDieFace :die="die" />
      <span
        v-if="die.use"
        class="tw-duel-die-use absolute inset-0 flex items-center justify-center text-white"
        role="img"
        :aria-label="useLabel(die)"
      >
        <component :is="USES[die.use].icon" class="h-1/2 w-1/2" aria-hidden="true" />
      </span>
    </component>
  </div>
</template>
