/** Token estimate and findings of the open page, read again while the column is open and the page changes. */
import { onScopeDispose, ref, watch, type Ref } from 'vue'
import { assistantService, type AssistantPageInfo, type AssistantPagePayload } from '@/services/assistantService'

const DELAY_MS = 400

export function usePageInfo(
  adventureId: Ref<string>,
  page: () => AssistantPagePayload,
  /** What makes a new request necessary; null while the column is closed. */
  key: () => string | null,
) {
  const info = ref<AssistantPageInfo | null>(null)
  let timer: ReturnType<typeof setTimeout> | undefined
  let request: AbortController | null = null

  function cancel(): void {
    clearTimeout(timer)
    request?.abort()
    request = null
  }

  async function load(): Promise<void> {
    const controller = new AbortController()
    request = controller
    // The column works without it, so a failure stays quiet.
    const result = await assistantService.pageInfo(adventureId.value, page(), controller.signal).catch(() => null)
    if (!controller.signal.aborted) info.value = result
  }

  watch(
    key,
    (value) => {
      cancel()
      // The findings belong to the page before.
      if (info.value) info.value = { ...info.value, findings: [] }
      if (value !== null) timer = setTimeout(() => void load(), DELAY_MS)
    },
    { immediate: true },
  )
  onScopeDispose(cancel)

  return info
}
