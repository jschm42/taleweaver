<script setup lang="ts">
import { computed } from 'vue'
import type { CardKind, CardRarity } from '@/types/cards'
import type { CardFormState } from '@/utils/cardDesignerForm'
import { CARD_KIND_OPTIONS, CARD_RARITY_OPTIONS } from '@/utils/cardRulesClient'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiRange from '@/components/ui/UiRange.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'
import UiToggle from '@/components/ui/UiToggle.vue'

/** Name, kind, rarity, values and flavor text of the card. */
const form = defineModel<CardFormState>('form', { required: true })

defineProps<{ nameError: string | null; disabled: boolean }>()

const KINDS = CARD_KIND_OPTIONS as { value: CardKind; label: string }[]
const RARITIES = CARD_RARITY_OPTIONS as { value: CardRarity; label: string }[]
const KIND_HINT: Record<CardKind, string> = {
  FIGHTER: 'Stays on a path, attacks and holds it.',
  TRICK: 'One effect on your turn, then it is discarded.',
  SEAL: 'Stays in play and changes a fighter, a path or your side.',
}

const permanent = computed({
  get: () => form.value.duration === null,
  set: (value: boolean) => {
    form.value.duration = value ? null : 3
  },
})

const duration = computed({
  get: () => form.value.duration ?? 3,
  set: (value: number) => {
    form.value.duration = value
  },
})
</script>

<template>
  <div class="space-y-5">
    <UiField label="Name" required :error="nameError">
      <UiInput v-model="form.name" maxlength="80" :disabled="disabled" placeholder="e.g. Harbor Lantern" />
    </UiField>

    <div class="space-y-1.5">
      <div class="wb-label">Kind</div>
      <UiSegmented v-model="form.kind" :options="KINDS" label="Card kind" :disabled="disabled" />
      <p class="wb-hint">{{ KIND_HINT[form.kind] }}</p>
    </div>

    <div class="space-y-1.5">
      <div class="wb-label">Rarity</div>
      <UiSegmented v-model="form.rarity" :options="RARITIES" label="Rarity" :disabled="disabled" />
    </div>

    <div class="grid grid-cols-1 sm:grid-cols-3 gap-5">
      <UiField label="Ember cost">
        <UiRange v-model="form.cost" :max="7" :disabled="disabled" />
      </UiField>
      <template v-if="form.kind === 'FIGHTER'">
        <UiField label="Might" info="Base damage. The value of the attack die is added to it.">
          <UiRange v-model="form.might" :max="20" :disabled="disabled" />
        </UiField>
        <UiField label="Endurance" info="Damage the fighter can take before it falls.">
          <UiRange v-model="form.endurance" :min="1" :max="30" :disabled="disabled" />
        </UiField>
      </template>
      <template v-if="form.kind === 'SEAL'">
        <UiToggle v-model="permanent" label="Permanent" :disabled="disabled" />
        <UiField v-if="!permanent" label="Duration in turns">
          <UiRange v-model="duration" :min="1" :max="10" :disabled="disabled" />
        </UiField>
      </template>
    </div>

    <UiField label="Flavor text" :count="form.flavor.length" :max-length="400">
      <UiTextarea
        v-model="form.flavor"
        :rows="2"
        maxlength="400"
        :disabled="disabled"
        placeholder="One atmospheric sentence about this card..."
      />
    </UiField>
  </div>
</template>
