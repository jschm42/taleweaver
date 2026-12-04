<script setup lang="ts">
/**
 * Whether players may start with characters from their own library, the limits those characters
 * are clamped to (stat rules) and the optional portrait redraw. Spec sections 5.3-5.5.
 */
import { computed } from 'vue'
import type { HeroSelection, StatRules } from '@/types/heroes'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSection from '@/components/ui/UiSection.vue'
import UiToggle from '@/components/ui/UiToggle.vue'

const selection = defineModel<HeroSelection>({ required: true })

type VitalKey = 'hp' | 'stamina' | 'mana'
const VITALS: { key: VitalKey; label: string }[] = [
  { key: 'hp', label: 'HP' },
  { key: 'stamina', label: 'Stamina' },
  { key: 'mana', label: 'Mana' },
]

const rules = computed<StatRules>(() => selection.value.stat_rules ?? {})

function parse(raw: string | number | null): number | null {
  const value = Number.parseInt(String(raw ?? ''), 10)
  return Number.isFinite(value) && value >= 0 ? value : null
}

/** Writes the rules back; no limit at all is stored as null. */
function update(change: (next: StatRules) => void): void {
  const next: StatRules = JSON.parse(JSON.stringify(rules.value))
  change(next)
  selection.value.stat_rules = Object.keys(next).length ? next : null
}

function setAttribute(bound: 'min' | 'max', raw: string | number | null): void {
  update((next) => {
    const current = { min: next.attributes?.min ?? 1, max: next.attributes?.max ?? 99 }
    const value = parse(raw)
    current[bound] = value ?? (bound === 'min' ? 1 : 99)
    if (current.min <= 1 && current.max >= 99) delete next.attributes
    else next.attributes = current
  })
}

function setBudget(raw: string | number | null): void {
  update((next) => {
    const value = parse(raw)
    if (value) next.attribute_budget = value
    else delete next.attribute_budget
  })
}

function setVital(key: VitalKey, index: 0 | 1, raw: string | number | null): void {
  update((next) => {
    const range: [number, number] = [...(next[key] ?? [0, 9999])] as [number, number]
    range[index] = parse(raw) ?? (index === 0 ? 0 : 9999)
    if (range[0] <= 0 && range[1] >= 9999) delete next[key]
    else next[key] = range
  })
}

function shown(value: number | undefined, unlimited: number): string {
  return value === undefined || value === unlimited ? '' : String(value)
}
</script>

<template>
  <div class="space-y-4">
    <UiToggle
      v-model="selection.allow_library"
      label="Players may bring their own characters"
      description="Characters from 'My characters' join the selection, limited by the rules below."
    />
    <UiToggle
      v-model="selection.allow_portrait_redraw"
      :disabled="!selection.allow_library"
      label="Offer a portrait redraw"
      description="The player may redraw their character's portrait in this adventure's image style."
    />

    <UiSection v-if="selection.allow_library" title="Limits for own characters">
      <p class="wb-hint mb-3">Empty fields set no limit. Presets are not limited.</p>
      <div class="grid gap-3 sm:grid-cols-3">
        <UiField label="Lowest attribute">
          <UiInput type="number" size="sm" :model-value="shown(rules.attributes?.min, 1)" @update:model-value="setAttribute('min', $event)" />
        </UiField>
        <UiField label="Highest attribute">
          <UiInput type="number" size="sm" :model-value="shown(rules.attributes?.max, 99)" @update:model-value="setAttribute('max', $event)" />
        </UiField>
        <UiField label="Attribute budget" hint="Sum of all six attributes.">
          <UiInput type="number" size="sm" :model-value="shown(rules.attribute_budget, 0)" @update:model-value="setBudget($event)" />
        </UiField>
      </div>
      <div class="mt-3 grid gap-3 sm:grid-cols-3">
        <div v-for="vital in VITALS" :key="vital.key" class="grid grid-cols-2 gap-2">
          <UiField :label="`${vital.label} min`">
            <UiInput type="number" size="sm" :model-value="shown(rules[vital.key]?.[0], 0)" @update:model-value="setVital(vital.key, 0, $event)" />
          </UiField>
          <UiField :label="`${vital.label} max`">
            <UiInput type="number" size="sm" :model-value="shown(rules[vital.key]?.[1], 9999)" @update:model-value="setVital(vital.key, 1, $event)" />
          </UiField>
        </div>
      </div>
    </UiSection>
  </div>
</template>
