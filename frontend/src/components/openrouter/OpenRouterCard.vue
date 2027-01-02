<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ListChecks } from 'lucide-vue-next'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import { isOpenRouterConnected, openRouterState } from '@/store/openRouter'
import ModelSetDialog from './ModelSetDialog.vue'
import OpenRouterConnect from './OpenRouterConnect.vue'

/** Top of the admin API keys page: the easiest way to a working setup. */
const isDialogOpen = ref(false)

// Back from the sign-in: offer the models right away.
onMounted(() => {
  isDialogOpen.value = openRouterState.justConnected
  openRouterState.justConnected = false
})
</script>

<template>
  <UiCard title="OpenRouter" description="One account for text and images from many providers. Sign in there; no key to copy.">
    <OpenRouterConnect origin="admin" />
    <UiButton v-if="isOpenRouterConnected" class="mt-3 max-sm:min-h-10" :icon="ListChecks" @click="isDialogOpen = true">Suggest models</UiButton>
    <ModelSetDialog v-model:open="isDialogOpen" />
  </UiCard>
</template>
