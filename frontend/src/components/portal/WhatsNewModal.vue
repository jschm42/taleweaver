<script setup lang="ts">
import { WHATS_NEW } from '@/constants/whatsNew'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiNotice from '@/components/ui/UiNotice.vue'

/** Changes that affect existing adventures, newest first (`constants/whatsNew.ts`). */
const open = defineModel<boolean>('open', { default: false })
const emit = defineEmits<{ close: [] }>()

function close(): void {
  open.value = false
  emit('close')
}
</script>

<template>
  <UiModal v-model:open="open" title="What's new" size="lg" @close="emit('close')">
    <div class="space-y-6">
      <article v-for="entry in WHATS_NEW" :key="entry.id" class="space-y-3">
        <header class="flex flex-wrap items-center gap-2">
          <h3 class="wb-subheading">{{ entry.title }}</h3>
          <UiBadge>v{{ entry.version }}</UiBadge>
        </header>
        <p>{{ entry.summary }}</p>
        <dl class="space-y-2">
          <div v-for="point in entry.points" :key="point.label">
            <dt class="font-medium text-wb-text">{{ point.label }}</dt>
            <dd>{{ point.text }}</dd>
          </div>
        </dl>
        <UiNotice v-if="entry.action" tone="info">{{ entry.action }}</UiNotice>
      </article>
    </div>
    <template #footer>
      <UiButton variant="primary" @click="close">Got it</UiButton>
    </template>
  </UiModal>
</template>
