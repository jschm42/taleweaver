<script setup lang="ts">
import type { CardFormState } from '@/utils/cardDesignerForm'
import { isLicenseUrl, LICENSE_NAMES, licenseUrlFor } from '@/utils/licensePresets'
import UiCombobox from '@/components/ui/UiCombobox.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'

/** Author, copyright and license, plus the card's ID and set. */
const form = defineModel<CardFormState>('form', { required: true })

defineProps<{ isEdit: boolean; disabled: boolean }>()

function setLicense(value: string): void {
  form.value.license = value
  form.value.license_url = licenseUrlFor(value, form.value.license_url)
}
</script>

<template>
  <div class="space-y-5">
    <p class="wb-hint">New cards start with the copyright and license from your profile.</p>
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
      <UiField label="Author">
        <UiInput v-model="form.author" maxlength="120" :disabled="disabled" placeholder="Creator name" />
      </UiField>
      <UiField label="Version">
        <UiInput v-model="form.version" maxlength="32" :disabled="disabled" placeholder="1.0" />
      </UiField>
      <UiField label="Copyright" class="sm:col-span-2">
        <UiInput v-model="form.copyright" maxlength="200" :disabled="disabled" placeholder="e.g. © 2026 Your Name" />
      </UiField>
      <UiField label="License">
        <UiCombobox
          :model-value="form.license"
          :options="LICENSE_NAMES"
          maxlength="100"
          :disabled="disabled"
          placeholder="e.g. CC BY 4.0"
          @update:model-value="setLicense"
        />
      </UiField>
      <UiField
        label="License URL"
        :error="isLicenseUrl(form.license_url) ? null : 'Enter a web address starting with http:// or https://.'"
      >
        <UiInput v-model="form.license_url" maxlength="500" :disabled="disabled" placeholder="https://..." />
      </UiField>
    </div>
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
