<script setup lang="ts">
import { Cloud, HardDrive, Plug } from 'lucide-vue-next'
import UiRadioCards from '@/components/ui/UiRadioCards.vue'
import WizardPage from './WizardPage.vue'
import type { SetupMode } from './wizardPresets'

const mode = defineModel<SetupMode>({ required: true })

defineProps<{
  /** Title of the adventure that is already in the library, if any. */
  firstAdventure?: string
}>()

const OPTIONS = [
  {
    value: 'openrouter' as SetupMode,
    icon: Plug,
    label: 'Connect with OpenRouter (recommended)',
    description: 'Sign in, choose one of three model sets, play. Text and images with one account, paid by use.',
  },
  {
    value: 'cloud' as SetupMode,
    icon: Cloud,
    label: 'Use my own API keys',
    description: 'For accounts at OpenAI, Anthropic, Google and others. You choose every model yourself.',
  },
  {
    value: 'local' as SetupMode,
    icon: HardDrive,
    label: 'Run locally',
    description: 'Ollama for text, Stable Diffusion for images, on your own hardware. No account needed.',
  },
]
</script>

<template>
  <WizardPage title="Welcome to TaleWeaver">
    <template #intro>
      The Game Master needs an AI model to tell stories. Images and a voice are optional. You can change everything
      later in the admin settings.
    </template>
    <UiRadioCards v-model="mode" :options="OPTIONS" label="How do you want to run TaleWeaver?" :columns="1" />
    <p v-if="firstAdventure" class="wb-hint">
      Your first adventure, <span class="font-medium text-wb-strong">{{ firstAdventure }}</span>, is already in your library.
    </p>
  </WizardPage>
</template>
