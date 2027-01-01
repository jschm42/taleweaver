import { ref, watch, type Ref } from 'vue'
import type { Router } from 'vue-router'
import { audioService } from '@/services/audioService'
import { gameViewService } from '@/services/gameViewService'
import { gameCommandService } from '@/services/gameCommandService'

type UseGameCommandFlowOptions = {
  routeId: Ref<string>
  sheet: Ref<any>
  isActionInputBlocked: Ref<boolean>
  isCombatActive: Ref<boolean>
  disconnect: () => void
  router: Router
  sendMessage: (content: string) => Promise<void>
  showMap: Ref<boolean>
  showSheet: Ref<boolean>
  showQuests: Ref<boolean>
  /** Calls Buzz for a hint (`/hint`). */
  openHint: () => void
  /** Opens the player guide (game hub Guide page), optionally on one topic (`/help <topic>`). */
  openHelp?: (topic: string | null) => void
  /** Opens the Rest dialog; false when the clock is off and `/rest` stays a short rest. */
  openRest?: () => boolean
  addNotification: (message: string, type?: 'info' | 'success' | 'error') => void
  emitSystemMessage: (message: string) => void
}

export function useGameCommandFlow(options: UseGameCommandFlowOptions) {
  const {
    routeId,
    sheet,
    isActionInputBlocked,
    isCombatActive,
    disconnect,
    router,
    sendMessage,
    showMap,
    showSheet,
    showQuests,
    addNotification,
    emitSystemMessage,
  } = options

  const showDebug = ref(false)
  const fullWorldDebug = ref<any | null>(null)
  const lastAudioErrorMessage = ref<string | null>(null)

  const goBack = () => {
    disconnect()
    router.push({ name: 'portal', query: { section: 'templates' } })
  }

  const openDebugInspector = async () => {
    if (!sheet.value?.debug_mode) {
      const msg = 'Debug mode is disabled. Type /debug on to activate.'
      addNotification(msg, 'info')
      emitSystemMessage(msg)
      return
    }

    if (!routeId.value) {
      fullWorldDebug.value = null
      return
    }

    fullWorldDebug.value = await gameViewService.fetchFullWorldDebug(routeId.value)
    showDebug.value = true
  }

  /** Runs a command from the debug inspector, then reloads its world data. */
  const runDebugCommand = async (command: string) => {
    await sendMessage(command)
    if (!routeId.value || !showDebug.value) return
    fullWorldDebug.value = await gameViewService.fetchFullWorldDebug(routeId.value)
  }

  const handlePlayerInput = async (content: string) => {
    // Unlock the AudioContext on every user send so async TTS play() is allowed.
    audioService.unlock()
    const normalized = content.trim().toLowerCase()

    if (normalized === '/exit' || normalized === '/quit') {
      goBack()
      return
    }

    if (normalized === '/help' || normalized.startsWith('/help ')) {
      const topic = content.trim().slice('/help'.length).trim()
      options.openHelp?.(topic || null)
      return
    }

    const uiCommand = gameCommandService.resolveUiPanelCommand(normalized)
    if (uiCommand) {
      if (uiCommand === 'map') {
        showMap.value = true
        return
      }

      if (uiCommand === 'sheet') {
        showSheet.value = true
        return
      }

      showQuests.value = true
      return
    }

    if (isActionInputBlocked.value) {
      const blockedMsg = 'The Game Master is still resolving your previous move.'
      addNotification(blockedMsg, 'info')
      emitSystemMessage(blockedMsg)
      return
    }

    if (normalized.startsWith('/inspect')) {
      showSheet.value = false
      showMap.value = false
      showQuests.value = false
    }

    if (isCombatActive.value && !gameCommandService.isAllowedCombatCommand(content)) {
      const blockedMsg = 'Battle limits your options: Attack, Run, Rest, or /consume <item>.'
      addNotification(blockedMsg, 'info')
      emitSystemMessage(blockedMsg)
      return
    }

    if (normalized === '/rest' && !isCombatActive.value && options.openRest?.()) return

    const specialCommand = gameCommandService.resolveSpecialCommand(normalized)
    if (specialCommand === 'hint') {
      options.openHint()
      return
    }

    if (specialCommand === 'debugRevealMap') {
      await sendMessage('/debug reveal_map')
      showMap.value = true
      return
    }

    if (specialCommand === 'debugSession') {
      await openDebugInspector()
      return
    }

    await sendMessage(content)
  }

  watch(() => audioService.lastError.value, (message) => {
    if (!message || message === lastAudioErrorMessage.value) return
    addNotification(message, 'error')
    lastAudioErrorMessage.value = message
  })

  return {
    showDebug,
    fullWorldDebug,
    goBack,
    openDebugInspector,
    runDebugCommand,
    handlePlayerInput,
  }
}
