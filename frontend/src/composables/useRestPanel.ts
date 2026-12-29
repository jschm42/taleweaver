/**
 * useRestPanel — state of the inline Rest dialog (action bar card "Rest", context menu, `/rest`).
 *
 * The dialog only opens while the adventure's clock runs (`sheet.can_rest`). Otherwise `/rest`
 * goes to the Game Master as a short rest. Confirming sends `/rest <duration>`; the backend
 * moves the clock (engine/turn/rest_flow.py).
 */
import { ref } from 'vue'

interface UseRestPanelOptions {
  canRest: () => boolean
  sendMessage: (command: string) => Promise<unknown>
  /** Closes the other inline prompts before the dialog opens. */
  beforeOpen: () => void
}

export function useRestPanel({ canRest, sendMessage, beforeOpen }: UseRestPanelOptions) {
  const showRestPanel = ref(false)

  /** Opens the dialog; false when time cannot be skipped here. */
  const openRestPanel = (): boolean => {
    if (!canRest()) return false
    beforeOpen()
    showRestPanel.value = true
    return true
  }

  const closeRestPanel = (): void => {
    showRestPanel.value = false
  }

  const submitRest = async (command: string): Promise<void> => {
    if (!showRestPanel.value) return
    closeRestPanel()
    await sendMessage(command)
  }

  return { showRestPanel, openRestPanel, closeRestPanel, submitRest }
}
