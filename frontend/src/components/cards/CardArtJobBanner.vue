<script setup lang="ts">
import { computed } from 'vue'
import { X, XCircle } from 'lucide-vue-next'
import type { DeckArtJobStatus } from '@/types/cards'
import UiBadge, { type BadgeTone } from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'

const props = defineProps<{
  job: DeckArtJobStatus
}>()

const emit = defineEmits<{
  cancel: []
  dismiss: []
}>()

const isRunning = computed(() => props.job.status === 'running')

const processedCount = computed(
  () => props.job.completed + props.job.skipped + props.job.failed,
)

const progressPct = computed(() => {
  if (props.job.total <= 0) return 0
  return Math.min(100, Math.round((processedCount.value / props.job.total) * 100))
})

const statusTone = computed<BadgeTone>(() => {
  if (props.job.status === 'running') return 'ai'
  if (props.job.status === 'completed') return props.job.failed > 0 ? 'warn' : 'accent'
  if (props.job.status === 'cancelled') return 'warn'
  return 'danger'
})

const statusLabel = computed(
  () => props.job.status.charAt(0).toUpperCase() + props.job.status.slice(1),
)
</script>

<template>
  <div class="rounded-xl border border-wb-line bg-wb-surface p-3 space-y-2">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div class="flex items-center gap-2 min-w-0">
        <UiSpinner v-if="isRunning" />
        <UiBadge :tone="statusTone">{{ statusLabel }}</UiBadge>
        <span v-if="job.current_card_name" class="wb-hint text-wb-text truncate">
          Drawing {{ job.current_card_name }}&hellip;
        </span>
      </div>

      <div class="flex items-center gap-2">
        <span class="wb-hint text-wb-muted">
          {{ processedCount }} / {{ job.total }}
          &middot; {{ job.completed }} generated
          <span v-if="job.skipped > 0">&middot; {{ job.skipped }} skipped</span>
          <span v-if="job.failed > 0" class="text-wb-danger">
            &middot; {{ job.failed }} failed
          </span>
        </span>

        <UiButton
          v-if="isRunning"
          variant="ghost"
          size="sm"
          :icon="XCircle"
          @click="emit('cancel')"
        >
          Cancel
        </UiButton>
        <UiIconButton
          v-else
          :icon="X"
          label="Dismiss"
          size="sm"
          @click="emit('dismiss')"
        />
      </div>
    </div>

    <div class="h-2 rounded-md bg-wb-canvas overflow-hidden">
      <div
        class="h-full bg-wb-ai rounded-md transition-all"
        :style="{ width: `${progressPct}%` }"
      />
    </div>

    <p v-if="job.error" class="wb-hint text-wb-danger">{{ job.error }}</p>
  </div>
</template>
