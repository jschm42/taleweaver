<script setup lang="ts">
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSection from '@/components/ui/UiSection.vue'

const ef = useEntityFormContext()
</script>

<template>
  <UiSection
    v-if="['WEAPON', 'WEARABLE'].includes(ef.currentItemType)"
    title="Stat modifiers"
    description="Added to the wearer's attributes and Armor Class while the item is equipped. 0 means no bonus; negative values are penalties."
    class="border-t border-wb-line pt-6"
  >
    <div class="grid grid-cols-2 gap-4 md:grid-cols-3">
      <UiField label="Strength">
        <UiInput v-model="ef.localForm.stat_modifier_strength" type="number" min="-999" max="999" />
      </UiField>
      <UiField label="Dexterity">
        <UiInput v-model="ef.localForm.stat_modifier_dexterity" type="number" min="-999" max="999" />
      </UiField>
      <UiField label="Intelligence">
        <UiInput v-model="ef.localForm.stat_modifier_intelligence" type="number" min="-999" max="999" />
      </UiField>
      <UiField label="Wisdom">
        <UiInput v-model="ef.localForm.stat_modifier_wisdom" type="number" min="-999" max="999" />
      </UiField>
      <UiField label="Charisma">
        <UiInput v-model="ef.localForm.stat_modifier_charisma" type="number" min="-999" max="999" />
      </UiField>
      <UiField label="Armor Class">
        <UiInput v-model="ef.localForm.stat_modifier_armor_class" type="number" min="-999" max="999" />
      </UiField>
    </div>
    <p class="wb-hint">Armor Class is added to the base AC of 10. Attribute bonuses add to the wearer's values.</p>
  </UiSection>
</template>
