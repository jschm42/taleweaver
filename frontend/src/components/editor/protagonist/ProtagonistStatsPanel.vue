<script setup lang="ts">
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSection from '@/components/ui/UiSection.vue'
import type { HeroPreset } from '@/types/heroes'

/**
 * Resources, attributes, armor and experience of one character (part of its draft). Library
 * characters have no experience: `showProgress` false hides it.
 */
const character = defineModel<HeroPreset & { exp?: number }>({ required: true })
withDefaults(defineProps<{ showProgress?: boolean }>(), { showProgress: true })

type StatKey = 'hp' | 'stamina' | 'mana' | 'strength' | 'dexterity' | 'intelligence' | 'wisdom' | 'charisma' | 'armor_class' | 'exp'

interface StatDef {
  key: StatKey
  label: string
  min: number
  max: number
}

const RESOURCES: StatDef[] = [
  { key: 'hp', label: 'Health (HP)', min: 0, max: 9999 },
  { key: 'stamina', label: 'Stamina', min: 0, max: 9999 },
  { key: 'mana', label: 'Mana', min: 0, max: 9999 },
]

const ATTRIBUTES: StatDef[] = [
  { key: 'strength', label: 'Strength', min: 1, max: 99 },
  { key: 'dexterity', label: 'Dexterity', min: 1, max: 99 },
  { key: 'intelligence', label: 'Intelligence', min: 1, max: 99 },
  { key: 'wisdom', label: 'Wisdom', min: 1, max: 99 },
  { key: 'charisma', label: 'Charisma', min: 1, max: 99 },
  { key: 'armor_class', label: 'Armor class', min: 1, max: 99 },
]

const EXPERIENCE: StatDef = { key: 'exp', label: 'Experience', min: 0, max: 9999999 }

function errorOf(stat: StatDef): string | null {
  const value = character.value[stat.key] ?? 0
  const valid = Number.isInteger(value) && value >= stat.min && value <= stat.max
  return valid ? null : `${stat.min}–${stat.max}`
}

function setValue(stat: StatDef, raw: string | number | null): void {
  const value = Number.parseInt(String(raw ?? ''), 10)
  character.value[stat.key] = Number.isFinite(value) ? value : 0
}
</script>

<template>
  <div class="space-y-8">
    <UiSection title="Resources" description="Starting values; they are also the maximum.">
      <div class="grid grid-cols-2 gap-4 sm:grid-cols-3">
        <UiField v-for="stat in RESOURCES" :key="stat.key" :label="stat.label" :error="errorOf(stat)">
          <UiInput :model-value="String(character[stat.key])" type="number" :min="stat.min" :max="stat.max" @update:model-value="setValue(stat, $event)" />
        </UiField>
      </div>
    </UiSection>

    <UiSection
      title="Attributes"
      description="10 is average. Attributes feed skill checks and attack rolls; armor class is what attackers must roll to hit."
      class="border-t border-wb-line pt-6"
    >
      <div class="grid grid-cols-2 gap-4 sm:grid-cols-3">
        <UiField v-for="stat in ATTRIBUTES" :key="stat.key" :label="stat.label" :error="errorOf(stat)">
          <UiInput :model-value="String(character[stat.key])" type="number" :min="stat.min" :max="stat.max" @update:model-value="setValue(stat, $event)" />
        </UiField>
      </div>
    </UiSection>

    <UiSection v-if="showProgress" title="Progress" class="border-t border-wb-line pt-6">
      <div class="grid grid-cols-2 gap-4 sm:grid-cols-3">
        <UiField :label="EXPERIENCE.label" hint="Starting experience points." :error="errorOf(EXPERIENCE)">
          <UiInput :model-value="String(character.exp)" type="number" :min="EXPERIENCE.min" @update:model-value="setValue(EXPERIENCE, $event)" />
        </UiField>
      </div>
    </UiSection>
  </div>
</template>
