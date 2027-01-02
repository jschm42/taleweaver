<script setup lang="ts">
import { ref } from 'vue'
import ModelSetPicker, { type ModelSetChoice } from '@/components/openrouter/ModelSetPicker.vue'
import OpenRouterConnect from '@/components/openrouter/OpenRouterConnect.vue'
import { applyModelSet, suggestImages } from '@/components/openrouter/applyModelSet'
import { configState } from '@/store/config'
import { isOpenRouterConnected } from '@/store/openRouter'
import { setVisualsOptOut, setupWizardState } from '@/store/setupWizard'
import WizardPage from './WizardPage.vue'

/** Sign in at OpenRouter, then take one of the suggested model sets for text and images. */
const choice = ref<ModelSetChoice>('')
const images = ref(suggestImages() && !setupWizardState.visualsOptOut)
const errorMessage = ref('')

async function save(): Promise<boolean> {
  errorMessage.value = ''
  if (!isOpenRouterConnected.value) {
    errorMessage.value = 'Connect with OpenRouter first, or skip this page.'
    return false
  }
  if (choice.value === 'keep') return true
  if (!choice.value) {
    errorMessage.value = 'Choose a model set, or skip this page.'
    return false
  }
  try {
    await applyModelSet(choice.value, images.value)
  } catch (error) {
    console.error('[SetupWizard] Applying the model set failed:', error)
    errorMessage.value = error instanceof Error ? error.message : 'The models could not be saved.'
    return false
  }
  if (images.value || !configState.hasT2iConfig) await setVisualsOptOut(!images.value)
  return true
}

defineExpose({ save })
</script>

<template>
  <WizardPage :title="isOpenRouterConnected ? 'Choose your models' : 'Connect with OpenRouter'" :error="errorMessage">
    <template #intro>
      <template v-if="isOpenRouterConnected">
        Three sets that work well with TaleWeaver. Better models write better stories and cost more.
      </template>
      <template v-else>
        OpenRouter gives you models from many providers with one account. You sign in there, approve TaleWeaver and come
        back. You pay OpenRouter for what you use, and you can set a spending limit there.
      </template>
    </template>
    <OpenRouterConnect origin="wizard" />
    <ModelSetPicker v-if="isOpenRouterConnected" v-model:choice="choice" v-model:images="images" allow-keep />
  </WizardPage>
</template>
