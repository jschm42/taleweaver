<script setup lang="ts">
import { RefreshCw } from 'lucide-vue-next'
import type { LibraryUpdate } from '@/types/cardLibrary'
import UiButton from '@/components/ui/UiButton.vue'
import UiNotice from '@/components/ui/UiNotice.vue'

/** Says that an installed deck or card has a newer release; installing stays the player's step. */
defineProps<{ update: LibraryUpdate }>()
defineEmits<{ view: [] }>()
</script>

<template>
  <UiNotice tone="info">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <span>
        Version {{ update.version }} of {{ update.title }} is available, you have
        {{ update.installed_version }}.
        <template v-if="update.edited">You changed it, so your version is never overwritten.</template>
      </span>
      <UiButton size="sm" :icon="RefreshCw" @click="$emit('view')">View update</UiButton>
    </div>
  </UiNotice>
</template>
