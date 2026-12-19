<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { Sparkles, XCircle } from 'lucide-vue-next'
import type {
  CardCatalogItem,
  DeckArtJobStatus,
  DeckArtQuality,
  DeckEntry,
} from '@/types/cards'
import { cardsService } from '@/services/cardsService'
import { useToast } from '@/composables/useToast'
import UiBadge, { type BadgeTone } from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiCheckbox from '@/components/ui/UiCheckbox.vue'
import UiField from '@/components/ui/UiField.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'

const POLL_INTERVAL_MS = 1500

const props = defineProps<{
  deckId: string
  cards: DeckEntry[]
  catalog: CardCatalogItem[]
  imageStyle: string | null
  styleOptions: string[]
}>()

const emit = defineEmits<{
  (e: 'update:imageStyle', value: string | null): void
  (e: 'cardsUpdated'): void
}>()

const toast = useToast()

const quality = ref<DeckArtQuality>('simple')
const overwriteExisting = ref(false)
const job = ref<DeckArtJobStatus | null>(null)
const isStarting = ref(false)
let pollTimer: number | null = null
let lastCompleted = 0

const QUALITY_OPTIONS: { value: DeckArtQuality; label: string }[] = [
  { value: 'simple', label: 'Simple model' },
  { value: 'advanced', label: 'Advanced model' },
]

const styleSelectOptions = computed(() => [
  { value: '', label: 'Default (no style override)' },
  ...props.styleOptions.map((style) => ({ value: style, label: style })),
])

const uniqueCardIds = computed(() => [...new Set(props.cards.map((e) => e.card_id))])

const cardsWithArtCount = computed(() => {
  const byId = new Map(props.catalog.map((c) => [c.id, c]))
  return uniqueCardIds.value.filter((id) => Boolean(byId.get(id)?.definition.image_url)).length
})

const isRunning = computed(() => job.value?.status === 'running')

const processedCount = computed(() => {
  if (!job.value) return 0
  return job.value.completed + job.value.skipped + job.value.failed
})

const progressPct = computed(() => {
  if (!job.value || job.value.total <= 0) return 0
  return Math.min(100, Math.round((processedCount.value / job.value.total) * 100))
})

const statusTone = computed<BadgeTone>(() => {
  if (!job.value) return 'neutral'
  if (job.value.status === 'running') return 'ai'
  if (job.value.status === 'completed') return job.value.failed > 0 ? 'warn' : 'accent'
  if (job.value.status === 'cancelled') return 'warn'
  return 'danger'
})

function stopPolling(): void {
  if (pollTimer !== null) {
    window.clearInterval(pollTimer)
    pollTimer = null
  }
}

function handleJobUpdate(next: DeckArtJobStatus | null): void {
  job.value = next
  if (!next) {
    stopPolling()
    return
  }
  if (next.completed > lastCompleted) {
    lastCompleted = next.completed
    emit('cardsUpdated')
  }
  if (next.status !== 'running') {
    stopPolling()
    emit('cardsUpdated')
  }
}

async function pollStatus(): Promise<void> {
  try {
    const res = await cardsService.getDeckImageJob(props.deckId)
    handleJobUpdate(res.job)
  } catch {
    // Keep last known job state across transient errors.
  }
}

function startPolling(): void {
  stopPolling()
  pollTimer = window.setInterval(() => {
    void pollStatus()
  }, POLL_INTERVAL_MS)
}

async function generateAll(): Promise<void> {
  if (uniqueCardIds.value.length === 0 || isRunning.value) return
  isStarting.value = true
  try {
    const res = await cardsService.generateDeckImages(props.deckId, {
      image_style: props.imageStyle || null,
      quality: quality.value,
      overwrite_existing: overwriteExisting.value,
    })
    lastCompleted = res.job.completed
    job.value = res.job
    if (res.job.status === 'running') startPolling()
    toast.success(`Started generating card art for ${res.job.total} cards.`)
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Could not start card art generation.')
  } finally {
    isStarting.value = false
  }
}

async function cancelJob(): Promise<void> {
  try {
    const res = await cardsService.cancelDeckImageJob(props.deckId)
    handleJobUpdate(res.job)
    toast.info('Cancellation requested.')
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Could not cancel generation job.')
  }
}

onMounted(async () => {
  await pollStatus()
  if (job.value) lastCompleted = job.value.completed
  if (job.value?.status === 'running') startPolling()
})

onBeforeUnmount(stopPolling)
</script>

<template>
  <UiCard title="Card artwork">
    <template #actions>
      <UiBadge tone="info">
        {{ cardsWithArtCount }} / {{ uniqueCardIds.length }} illustrated
      </UiBadge>
    </template>

    <div class="space-y-4">
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4 items-end">
        <UiField
          label="Image style"
          hint="Uses the server image style catalog; saved cards keep 2:3 illustration-only art."
        >
          <UiSelect
            :model-value="imageStyle || ''"
            :options="styleSelectOptions"
            @update:model-value="(v) => emit('update:imageStyle', String(v) || null)"
          />
        </UiField>

        <UiField label="Image model">
          <UiSegmented v-model="quality" :options="QUALITY_OPTIONS" label="Image model quality" />
        </UiField>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-3">
        <UiCheckbox
          v-model="overwriteExisting"
          label="Redraw cards that already have artwork"
        />

        <div class="flex items-center gap-2">
          <UiButton
            v-if="isRunning"
            variant="ghost"
            size="sm"
            :icon="XCircle"
            @click="cancelJob"
          >
            Cancel
          </UiButton>
          <UiButton
            variant="ai"
            :icon="Sparkles"
            :disabled="uniqueCardIds.length === 0 || isRunning"
            :loading="isStarting"
            @click="generateAll"
          >
            Generate all card images
          </UiButton>
        </div>
      </div>

      <div
        v-if="job"
        class="rounded-md border border-wb-line bg-wb-canvas p-3 space-y-2"
      >
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="flex items-center gap-2">
            <UiSpinner v-if="isRunning" />
            <UiBadge :tone="statusTone">
              {{ job.status.charAt(0).toUpperCase() + job.status.slice(1) }}
            </UiBadge>
            <span v-if="job.current_card_name" class="wb-hint text-wb-text">
              Drawing {{ job.current_card_name }}&hellip;
            </span>
          </div>
          <span class="wb-hint text-wb-muted">
            {{ processedCount }} / {{ job.total }}
            &middot; {{ job.completed }} generated
            &middot; {{ job.skipped }} skipped
            <span v-if="job.failed > 0" class="text-wb-danger">
              &middot; {{ job.failed }} failed
            </span>
          </span>
        </div>

        <div class="h-2 rounded-md bg-wb-surface overflow-hidden">
          <div
            class="h-full bg-wb-ai rounded-md transition-all"
            :style="{ width: `${progressPct}%` }"
          />
        </div>

        <p v-if="job.error" class="wb-hint text-wb-danger">{{ job.error }}</p>
      </div>
    </div>
  </UiCard>
</template>
