/** Token estimate of both context levels, measured again while the column is open and the page changes. */
import { onScopeDispose, ref, watch, type Ref } from 'vue'
import { assistantService, type AssistantEstimate, type AssistantPagePayload } from '@/services/assistantService'

const DELAY_MS = 400

export function useContextEstimate(
  adventureId: Ref<string>,
  page: () => AssistantPagePayload,
  /** What makes a new measurement necessary; null while the column is closed. */
  key: () => string | null,
) {
  const estimate = ref<AssistantEstimate | null>(null)
  let timer: ReturnType<typeof setTimeout> | undefined
  let request: AbortController | null = null

  function cancel(): void {
    clearTimeout(timer)
    request?.abort()
    request = null
  }

  async function measure(): Promise<void> {
    const controller = new AbortController()
    request = controller
    // Without an estimate the switch still works, so a failure stays quiet.
    const result = await assistantService.estimate(adventureId.value, page(), controller.signal).catch(() => null)
    if (!controller.signal.aborted) estimate.value = result
  }

  watch(
    key,
    (value) => {
      cancel()
      if (value !== null) timer = setTimeout(() => void measure(), DELAY_MS)
    },
    { immediate: true },
  )
  onScopeDispose(cancel)

  return estimate
}
