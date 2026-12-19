<script setup lang="ts" generic="T extends ContentCreditFields">
import type { ContentCreditFields } from '@/types/cardPackages'
import { isLicenseUrl, LICENSE_NAMES, licenseUrlFor } from '@/utils/licensePresets'
import UiCombobox from '@/components/ui/UiCombobox.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'

/** Author, copyright and license with its URL. The default slot sits next to the author. */
const credits = defineModel<T>({ required: true })

defineProps<{ disabled?: boolean }>()

function setLicense(value: string): void {
  credits.value.license = value
  credits.value.license_url = licenseUrlFor(value, credits.value.license_url)
}
</script>

<template>
  <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
    <UiField label="Author">
      <UiInput v-model="credits.author" maxlength="120" :disabled="disabled" placeholder="Creator name" />
    </UiField>
    <slot />
    <UiField label="Copyright" class="sm:col-span-2">
      <UiInput v-model="credits.copyright" maxlength="200" :disabled="disabled" placeholder="e.g. © 2026 Your Name" />
    </UiField>
    <UiField label="License">
      <UiCombobox
        :model-value="credits.license"
        :options="LICENSE_NAMES"
        maxlength="100"
        :disabled="disabled"
        placeholder="e.g. CC BY 4.0"
        @update:model-value="setLicense"
      />
    </UiField>
    <UiField
      label="License URL"
      :error="isLicenseUrl(credits.license_url) ? null : 'Enter a web address starting with http:// or https://.'"
    >
      <UiInput v-model="credits.license_url" maxlength="500" :disabled="disabled" placeholder="https://..." />
    </UiField>
  </div>
</template>
