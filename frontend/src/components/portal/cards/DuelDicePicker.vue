<script setup lang="ts">
import { computed } from 'vue'
import { Plus, X } from 'lucide-vue-next'
import type { DiceSet, DieDefinition } from '@/types/cards'

/** The dice of the duel, as preset ids: both sides roll the same bag. */
const props = defineProps<{ presets: DieDefinition[]; sets: DiceSet[] }>()
const dice = defineModel<string[]>({ required: true })

const MIN_DICE = 3
const MAX_DICE = 5

const byId = computed(() => new Map(props.presets.map((die) => [die.id, die])))
const hasStar = computed(() => dice.value.some((id) => byId.value.get(id)?.faces.includes('STAR')))

function faces(die: DieDefinition | undefined): string {
  return die ? die.faces.map((face) => (face === 'STAR' ? '★' : face)).join(' ') : ''
}

function isActive(set: DiceSet): boolean {
  return [...set.dice].sort().join() === [...dice.value].sort().join()
}

function removeDie(index: number): void {
  dice.value = dice.value.filter((_, position) => position !== index)
}
</script>

<template>
  <fieldset class="space-y-2 text-xs">
    <legend class="mb-1 font-semibold text-slate-300">
      Dice for both players
      <span class="font-normal text-slate-400">({{ dice.length }} of {{ MIN_DICE }} to {{ MAX_DICE }})</span>
    </legend>
    <div class="flex flex-wrap gap-1.5">
      <button
        v-for="set in sets"
        :key="set.id"
        type="button"
        class="rounded-md border px-2.5 py-1 font-semibold"
        :class="
          isActive(set)
            ? 'border-amber-400 bg-amber-500/20 text-amber-200'
            : 'border-slate-700 bg-slate-950 text-slate-300 hover:border-amber-300/60'
        "
        :aria-pressed="isActive(set)"
        @click="dice = [...set.dice]"
      >
        {{ set.name }}
      </button>
    </div>
    <ul class="flex flex-wrap gap-1.5" aria-label="Chosen dice">
      <li
        v-for="(id, index) in dice"
        :key="`${id}-${index}`"
        class="flex items-center gap-2 rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-slate-200"
      >
        <span>
          {{ byId.get(id)?.name ?? id }}
          <span class="block font-mono text-slate-400">{{ faces(byId.get(id)) }}</span>
        </span>
        <button
          type="button"
          class="rounded p-0.5 text-slate-400 hover:bg-slate-800 hover:text-white disabled:opacity-30"
          :disabled="dice.length <= MIN_DICE"
          :aria-label="`Remove ${byId.get(id)?.name ?? id}`"
          @click="removeDie(index)"
        >
          <X class="w-3.5 h-3.5" aria-hidden="true" />
        </button>
      </li>
    </ul>
    <div v-if="dice.length < MAX_DICE" class="flex flex-wrap gap-1.5" aria-label="Add a die">
      <button
        v-for="die in presets"
        :key="die.id"
        type="button"
        class="inline-flex items-center gap-1 rounded-md border border-dashed border-slate-700 px-2 py-1 text-slate-300 hover:border-amber-300/60 hover:text-white"
        :title="faces(die)"
        :aria-label="`Add ${die.name}`"
        @click="dice = [...dice, die.id]"
      >
        <Plus class="w-3 h-3" aria-hidden="true" /> {{ die.name }}
      </button>
    </div>
    <p v-if="!hasStar" class="text-slate-400">
      Without a star die, card effects that need a rolled star never happen.
    </p>
  </fieldset>
</template>
