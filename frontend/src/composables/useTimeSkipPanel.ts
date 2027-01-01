/**
 * useTimeSkipPanel — state of the inline dialog of a bed, a campfire or an hourglass.
 *
 * Confirming sends `/time_skip <item> | <duration>`; the backend checks the item and moves the
 * clock (engine/turn/time_skip_flow.py).
 */
import { ref } from 'vue'
import { timeSkipOf } from '@/utils/timeSkip'

interface UseTimeSkipPanelOptions {
  /** Everything in reach: the scene's items and the carried ones. */
  items: () => any[]
  sendMessage: (command: string) => Promise<unknown>
  /** Closes the other inline prompts before the dialog opens. */
  beforeOpen: () => void
}

export function useTimeSkipPanel({ items, sendMessage, beforeOpen }: UseTimeSkipPanelOptions) {
  const timeSkipItem = ref<any>(null)

  /** Opens the dialog of an item (or its id or name); false when it offers no time. */
  const openTimeSkip = (target: any): boolean => {
    const wanted = String(target?.id ?? target ?? '').toLowerCase()
    const item = items().find((entry) =>
      [entry?.id, entry?.name].some((key) => String(key ?? '').toLowerCase() === wanted))
    if (!timeSkipOf(item)) return false
    beforeOpen()
    timeSkipItem.value = item
    return true
  }

  const closeTimeSkip = (): void => {
    timeSkipItem.value = null
  }

  const submitTimeSkip = async (command: string): Promise<void> => {
    if (!timeSkipItem.value) return
    closeTimeSkip()
    await sendMessage(command)
  }

  return { timeSkipItem, openTimeSkip, closeTimeSkip, submitTimeSkip }
}
