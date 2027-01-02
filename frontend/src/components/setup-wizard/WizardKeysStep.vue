<script setup lang="ts">
import { computed, ref } from 'vue'
import { api } from '@/composables/useApi'
import { settingsService } from '@/services/settingsService'
import { refreshConfig } from '@/store/config'
import { invalidateProviderModels } from '@/store/providerModels'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import WizardPage from './WizardPage.vue'
import { KEY_PROVIDERS, type SetupMode } from './wizardPresets'

const props = defineProps<{ mode: SetupMode }>()
const emit = defineEmits<{ (e: 'useOpenrouter'): void }>()

const drafts = ref<Record<string, string>>({})
const errorMessage = ref('')
const configuredKeys = computed(() => settingsService.configuredKeys.value)

function keyStatus(provider: string): 'env' | 'saved' | 'missing' {
  const key = configuredKeys.value[provider]
  if (!key) {
    return 'missing'
  }
  return key.is_env ? 'env' : 'saved'
}

async function save(): Promise<boolean> {
  errorMessage.value = ''
  const entries = Object.entries(drafts.value).filter(([, value]) => value.trim())
  const failed: string[] = []
  for (const [provider, value] of entries) {
    try {
      await api.saveApiKey(provider, value)
      invalidateProviderModels(provider)
    } catch (error) {
      console.error(`[SetupWizard] Saving ${provider} key failed:`, error)
      failed.push(provider)
    }
  }
  if (entries.length > 0) {
    await settingsService.fetchSettings()
    await refreshConfig()
  }
  drafts.value = Object.fromEntries(failed.map((provider) => [provider, drafts.value[provider]]))
  if (failed.length > 0) {
    errorMessage.value = `Could not save: ${failed.join(', ')}.`
    return false
  }
  return true
}

/** Typed keys are kept: the sign-in leaves this page. */
async function switchToOpenRouter(): Promise<void> {
  if (await save()) emit('useOpenrouter')
}

defineExpose({ save })
</script>

<template>
  <WizardPage title="API keys" :error="errorMessage">
    <template #intro>
      <template v-if="props.mode === 'local'">
        Running locally needs no keys. Add one only to mix in a cloud provider, for example for images or voice.
      </template>
      <template v-else>
        Add a key for at least one text provider. Keys are stored encrypted on the server and never shown again.
      </template>
    </template>

    <ul class="divide-y divide-wb-line border-y border-wb-line">
      <li v-for="provider in KEY_PROVIDERS" :key="provider.id" class="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:gap-4">
        <div class="shrink-0 sm:w-48">
          <p class="wb-label !text-wb-strong">{{ provider.name }}</p>
          <p class="wb-hint">{{ provider.uses }}</p>
        </div>
        <UiBadge v-if="keyStatus(provider.id) === 'env'" tone="info">Provided by the server environment</UiBadge>
        <div v-else class="flex min-w-0 flex-1 items-center gap-2">
          <UiInput
            v-model="drafts[provider.id]"
            type="password"
            autocomplete="off"
            :aria-label="`${provider.name} API key`"
            :placeholder="keyStatus(provider.id) === 'saved' ? 'Saved. Enter a new key to replace it' : 'Paste API key'"
          />
          <UiBadge v-if="keyStatus(provider.id) === 'saved'" tone="accent">Saved</UiBadge>
          <UiButton v-else-if="provider.id === 'openrouter'" class="max-sm:min-h-11" @click="switchToOpenRouter">Sign in instead</UiButton>
        </div>
      </li>
    </ul>
  </WizardPage>
</template>
