import { computed, onBeforeUnmount, ref } from 'vue'
import type { DeckArtJobStatus, DeckArtQuality } from '@/types/cards'
import { cardsService } from '@/services/cardsService'
import { useToast } from '@/composables/useToast'

const POLL_INTERVAL_MS = 1500

export function useCardArtJob(onProgress: () => Promise<void> | void) {
  const toast = useToast()

  const job = ref<DeckArtJobStatus | null>(null)
  const starting = ref(false)
  const dismissedJobId = ref<string | null>(null)
  let pollTimer: number | null = null
  let lastCompleted = 0

  const isRunning = computed(() => job.value?.status === 'running')
  const showBanner = computed(() =>
    Boolean(job.value && (isRunning.value || job.value.job_id !== dismissedJobId.value)),
  )

  function stopPolling(): void {
    if (pollTimer !== null) {
      window.clearInterval(pollTimer)
      pollTimer = null
    }
  }

  function handleUpdate(next: DeckArtJobStatus | null): void {
    job.value = next
    if (!next) {
      stopPolling()
      return
    }
    if (next.completed > lastCompleted) {
      lastCompleted = next.completed
      void onProgress()
    }
    if (next.status !== 'running') {
      stopPolling()
      void onProgress()
    }
  }

  async function poll(): Promise<void> {
    try {
      const res = await cardsService.getCardsImageJob()
      handleUpdate(res.job)
    } catch {
      // Keep last known job state across transient errors.
    }
  }

  function startPolling(): void {
    stopPolling()
    pollTimer = window.setInterval(() => {
      void poll()
    }, POLL_INTERVAL_MS)
  }

  async function start(
    cardIds: string[],
    options: { imageStyle: string | null; quality: DeckArtQuality },
  ): Promise<boolean> {
    if (cardIds.length === 0 || isRunning.value) return false
    starting.value = true
    try {
      const res = await cardsService.generateCardsImages({
        card_ids: cardIds,
        image_style: options.imageStyle,
        quality: options.quality,
        overwrite_existing: false,
      })
      lastCompleted = res.job.completed
      job.value = res.job
      dismissedJobId.value = null
      if (res.job.status === 'running') startPolling()
      toast.success(`Started generating card art for ${res.job.total} cards.`)
      return true
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : 'Could not start card art generation.')
      return false
    } finally {
      starting.value = false
    }
  }

  async function cancel(): Promise<void> {
    try {
      const res = await cardsService.cancelCardsImageJob()
      handleUpdate(res.job)
      toast.info('Cancellation requested.')
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : 'Could not cancel generation job.')
    }
  }

  function dismiss(): void {
    dismissedJobId.value = job.value?.job_id ?? null
  }

  async function syncInitialStatus(): Promise<void> {
    try {
      const res = await cardsService.getCardsImageJob()
      if (!res.job) return
      job.value = res.job
      lastCompleted = res.job.completed
      if (res.job.status === 'running') startPolling()
      else dismissedJobId.value = res.job.job_id
    } catch {
      // Ignore status lookup failures on initial mount.
    }
  }

  onBeforeUnmount(stopPolling)

  return {
    job,
    starting,
    isRunning,
    showBanner,
    start,
    cancel,
    dismiss,
    syncInitialStatus,
  }
}
