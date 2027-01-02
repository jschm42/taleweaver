<script setup lang="ts">
import { Wand2 } from 'lucide-vue-next'
import { missingSetupAreas, openSetupWizard, showSetupWizardButton } from '@/store/setupWizard'
</script>

<template>
  <button
    v-if="showSetupWizardButton"
    type="button"
    class="flex items-center gap-2 rounded-md border border-wb-warn/30 bg-wb-warn-soft px-3 py-1.5 font-wb text-wb-warn-text transition-colors hover:border-wb-warn/60"
    title="Open the setup assistant"
    @click="openSetupWizard"
  >
    <Wand2 class="h-4 w-4" aria-hidden="true" />
    <span class="hidden sm:inline wb-label !text-current">Finish setup</span>
    <span class="flex h-5 min-w-5 items-center justify-center rounded-full bg-wb-warn px-1 wb-label !text-wb-canvas">
      {{ missingSetupAreas.length }}
    </span>
  </button>
</template>
