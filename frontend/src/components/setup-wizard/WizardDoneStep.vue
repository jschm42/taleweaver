<script setup lang="ts">
import { computed } from 'vue'
import { CheckCircle2, CircleDashed, MinusCircle } from 'lucide-vue-next'
import { settingsService } from '@/services/settingsService'
import { configState } from '@/store/config'
import { setupWizardState } from '@/store/setupWizard'
import UiButton from '@/components/ui/UiButton.vue'
import WizardPage from './WizardPage.vue'

defineProps<{
  isStarting: boolean
  error: string
  /** Title of the adventure to start with; without one the online library is offered. */
  firstAdventure?: string
}>()

const emit = defineEmits<{
  (e: 'play'): void
  (e: 'open-library'): void
  (e: 'open-admin'): void
}>()

type RowStatus = 'ok' | 'off' | 'missing'

const ICONS = { ok: CheckCircle2, off: MinusCircle, missing: CircleDashed }
const COLORS = { ok: 'text-wb-accent-text', off: 'text-wb-faint', missing: 'text-wb-warn-text' }

const rows = computed((): { label: string; status: RowStatus; detail: string }[] => {
  const keyCount = Object.keys(settingsService.configuredKeys.value).length
  const llm = settingsService.llmForm.value
  const t2i = settingsService.t2iForm.value
  const visualsStatus: RowStatus = configState.hasT2iConfig ? 'ok' : setupWizardState.visualsOptOut ? 'off' : 'missing'
  return [
    {
      label: 'API keys',
      status: keyCount > 0 ? 'ok' : 'off',
      detail: keyCount > 0 ? `${keyCount} configured` : 'None (fine for local models)',
    },
    {
      label: 'Intelligence',
      status: configState.hasLlmConfig ? 'ok' : 'missing',
      detail: configState.hasLlmConfig ? `${llm.complex_model} · ${llm.small_model}` : 'Required to play',
    },
    {
      label: 'Visuals',
      status: visualsStatus,
      detail: { ok: t2i.advanced_model, off: 'Text-only', missing: 'Not configured' }[visualsStatus],
    },
    {
      label: 'Voice',
      status: configState.isTtsEnabled ? 'ok' : 'off',
      detail: configState.isTtsEnabled ? settingsService.ttsForm.value.selected_model : 'Off',
    },
  ]
})
</script>

<template>
  <WizardPage :title="configState.hasLlmConfig ? 'You are ready to play' : 'Almost there'" :error="error">
    <template #intro>Token limits, the Play-Agent, image quality and more are in the admin settings.</template>

    <ul class="divide-y divide-wb-line border-y border-wb-line">
      <li v-for="row in rows" :key="row.label" class="flex items-center gap-3 py-3">
        <component :is="ICONS[row.status]" class="h-5 w-5 shrink-0" :class="COLORS[row.status]" aria-hidden="true" />
        <span class="w-24 shrink-0 wb-label !text-wb-strong">{{ row.label }}</span>
        <span class="min-w-0 break-words wb-hint">{{ row.detail }}</span>
      </li>
    </ul>

    <div class="flex flex-wrap gap-2">
      <UiButton
        v-if="firstAdventure"
        variant="primary"
        class="min-h-11"
        :loading="isStarting"
        :disabled="!configState.hasLlmConfig"
        @click="emit('play')"
      >
        Play {{ firstAdventure }}
      </UiButton>
      <UiButton v-else variant="primary" class="min-h-11" @click="emit('open-library')">Choose an adventure</UiButton>
      <UiButton class="min-h-11" @click="emit('open-admin')">Advanced settings</UiButton>
    </div>
  </WizardPage>
</template>
