<script setup lang="ts">
import { computed, watch } from 'vue'
import type { ModelKind } from '@/composables/useApi'
import ModelCombobox from '@/components/common/ModelCombobox.vue'
import WizardTestResult from './WizardTestResult.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { CONTROL_INPUT_CLASS } from '@/components/ui/fieldContext'
import { needsKey } from './wizardPresets'

/** One model role: provider + discovered model (manual entry allowed) + optional connection test. */
const provider = defineModel<string>('provider', { required: true })
const model = defineModel<string>('model', { required: true })

const props = defineProps<{
  id: string
  label: string
  hint?: string
  kind: ModelKind
  providers: { id: string; name: string }[]
  configuredKeys: Record<string, unknown>
  presetFor: (provider: string) => string
  baseUrlFor?: (provider: string) => string
  testKey: string
  testLabel: string
  /** Shows a second button that runs the capability probes of the model's pass. */
  capabilityLabel?: string
}>()

const emit = defineEmits<{ (e: 'test'): void; (e: 'testCapabilities'): void }>()

const providerNeedsKey = computed((): boolean => needsKey(provider.value, props.configuredKeys))
const providerOptions = computed(() => props.providers.map((entry) => ({
  value: entry.id,
  label: needsKey(entry.id, props.configuredKeys) ? `${entry.name} (no API key)` : entry.name,
})))
const baseUrl = computed((): string => props.baseUrlFor?.(provider.value) ?? '')

// A user-picked provider gets its recommended model; hydration sets both at once and is not affected.
watch(provider, (next) => {
  model.value = props.presetFor(next)
})
</script>

<template>
  <section class="space-y-3 border-t border-wb-line pt-4">
    <div>
      <h4 class="wb-subheading">{{ props.label }}</h4>
      <p v-if="props.hint" class="wb-hint">{{ props.hint }}</p>
    </div>
    <div class="grid gap-3 sm:grid-cols-2">
      <UiField :id="`${props.id}-provider`" label="Provider">
        <UiSelect v-model="provider" :options="providerOptions" />
      </UiField>
      <UiField :id="`${props.id}-model`" label="Model">
        <ModelCombobox
          v-model="model"
          :input-id="`${props.id}-model`"
          :provider="provider"
          :kind="props.kind"
          :base-url="baseUrl"
          :input-class="`${CONTROL_INPUT_CLASS} pr-10 font-mono`"
        />
      </UiField>
    </div>
    <p v-if="providerNeedsKey" class="wb-hint !text-wb-warn-text">
      No API key for this provider yet. Go back to the API keys page to add it.
    </p>
    <div class="flex flex-wrap items-center gap-2">
      <UiButton class="max-sm:min-h-10" :disabled="!model || providerNeedsKey" @click="emit('test')">{{ props.testLabel }}</UiButton>
      <UiButton
        v-if="props.capabilityLabel"
        class="max-sm:min-h-10"
        :disabled="!model || providerNeedsKey"
        @click="emit('testCapabilities')"
      >
        {{ props.capabilityLabel }}
      </UiButton>
      <WizardTestResult :test-key="props.testKey" />
    </div>
  </section>
</template>
