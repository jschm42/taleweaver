<script setup lang="ts">
import type { CardFormState } from '@/utils/cardDesignerForm'
import CreditsFields from '@/components/cards/CreditsFields.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'

/** Author, copyright and license, plus the card's ID and set. */
const form = defineModel<CardFormState>('form', { required: true })

defineProps<{ isEdit: boolean; releasedVersion: string | null; disabled: boolean }>()
</script>

<template>
  <div class="space-y-5">
    <p class="wb-hint">New cards start with the copyright and license from your profile.</p>
    <CreditsFields v-model="form" :disabled="disabled">
      <UiField
        label="Version"
        :hint="releasedVersion ? `Version ${releasedVersion} is exported. A changed card needs a higher one.` : undefined"
      >
        <UiInput v-model="form.version" maxlength="32" :disabled="disabled" placeholder="1.0" />
      </UiField>
    </CreditsFields>
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-4 border-t border-wb-line pt-5">
      <UiField label="Set" hint="Groups cards in the collection.">
        <UiInput v-model="form.set_id" maxlength="80" :disabled="disabled" placeholder="OWN" />
      </UiField>
      <UiField label="Card ID" :hint="isEdit ? 'Fixed once the card exists.' : 'Leave empty to derive it from the name.'">
        <UiInput v-model="form.id" mono maxlength="64" :disabled="disabled || isEdit" placeholder="HARBOR_LANTERN" />
      </UiField>
    </div>
  </div>
</template>
