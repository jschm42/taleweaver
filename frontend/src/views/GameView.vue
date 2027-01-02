<script setup lang="ts">
/**
 * GameView — The active adventure screen
 *
 * Connects to the given game session and displays the chat,
 * intercepting commands and showing the character sheet + world map.
 */
import { ref, watch, computed, nextTick, onBeforeUnmount, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import CharacterSheetModal from '@/components/game/CharacterSheetModal.vue'
import { applyOptimisticEquip, applyOptimisticUnequip } from '@/components/game/sheet/optimisticEquipment'
import MapModal from '@/components/game/MapModal.vue'
import GameAudioToggle from '@/components/game/GameAudioToggle.vue'
import QuestsModal from '@/components/game/QuestsModal.vue'
import BuzzHintOverlay from '@/components/game/BuzzHintOverlay.vue'
import { useBuzzHint } from '@/composables/useBuzzHint'
import GameHubDialog from '@/components/game/hub/GameHubDialog.vue'
import HelpCenter from '@/components/help/HelpCenter.vue'
import { activeHelpContexts } from '@/help/helpContext'
import { resolveHelpTopic } from '@/help/helpContent'
import { useGameHub, useHubShortcuts, type HubTabId } from '@/composables/useGameHub'
import ImmersiveGameView from '@/components/game/ImmersiveGameView.vue'
import { usePlayAgentAutoLoop } from '@/composables/usePlayAgent'
import FightDialogModal from '@/components/game/FightDialogModal.vue'
import ContainerPanel from '@/components/game/prompts/ContainerPanel.vue'
import GivePanel from '@/components/game/prompts/GivePanel.vue'
import RecruitPanel from '@/components/game/prompts/RecruitPanel.vue'
import RestPanel from '@/components/game/prompts/RestPanel.vue'
import TimeSkipPanel from '@/components/game/prompts/TimeSkipPanel.vue'
import { useGivePanel } from '@/composables/useGivePanel'
import { useRecruitPanel } from '@/composables/useRecruitPanel'
import { useRestPanel } from '@/composables/useRestPanel'
import { useTimeSkipPanel } from '@/composables/useTimeSkipPanel'
import LockUnlockPanel from '@/components/game/prompts/LockUnlockPanel.vue'
import SwitchStatePanel from '@/components/game/prompts/SwitchStatePanel.vue'
import { hasSwitchConfig, isDedicatedSwitch } from '@/components/game/immersive/switchState'
import DialogChoicePanel from '@/components/game/DialogChoicePanel.vue'
import SwitchUnlockPanel from '@/components/game/prompts/SwitchUnlockPanel.vue'
import TextLogPanel from '@/components/game/prompts/TextLogPanel.vue'
import CombinePanel from '@/components/game/prompts/CombinePanel.vue'
import AdventureGeneratorModal from '@/components/game/AdventureGeneratorModal.vue'
import ExitSessionModal from '@/components/game/ExitSessionModal.vue'
import GameHoverTooltip from '@/components/game/GameHoverTooltip.vue'
import GameNotificationsOverlay from '@/components/game/GameNotificationsOverlay.vue'
import ChroniclesModal from '@/components/game/ChroniclesModal.vue'
import CheckpointRestoreConfirmModal from '@/components/game/CheckpointRestoreConfirmModal.vue'
import ContextMenu from '@/components/game/ContextMenu.vue'
import SetupWarningBanner from '@/components/portal/SetupWarningBanner.vue'
import SessionNoteModal from '@/components/portal/SessionNoteModal.vue'
import SessionSettingsModal from '@/components/game/SessionSettingsModal.vue'
import type { SessionSettingsPayload, SettingsTabId } from '@/components/game/settings/types'
import { useTextDensity } from '@/skins/useTextDensity'
import { useTextScale } from '@/skins/useTextScale'
import { useSceneSidebar } from '@/skins/useSceneSidebar'
import { describeAutoSkin, resolveSkin, skinPreferenceOf } from '@/skins/skinRegistry'
import { useSheetSkin } from '@/skins/useSheetSkin'
import { provideDialogSkin } from '@/skins/dialogSkin'
import WorldMemoriesModal from '@/components/game/WorldMemoriesModal.vue'
import DebugModal from '@/components/game/DebugModal.vue'
import { api } from '@/composables/useApi'
import { useRegionExpansion } from '@/composables/useRegionExpansion'
import { configState, refreshConfig } from '@/store/config'
import { useCheckRoll } from '@/composables/useCheckRoll'
import { useGameSocket } from '@/composables/useGameSocket'
import { useReadingHelp } from '@/composables/useReadingHelp'
import { useNotifications } from '@/composables/useNotifications'
import { useGameAutoSpeak } from '@/composables/useGameAutoSpeak'
import { usePlayerMusic } from '@/composables/usePlayerMusic'
import { useGameAudio } from '@/composables/useGameAudio'
import { useCutscenePlayer } from '@/composables/useCutscenePlayer'
import CutsceneOverlay from '@/components/game/immersive/CutsceneOverlay.vue'
import RestOverlay from '@/components/game/rest/RestOverlay.vue'
import { useRestCurtain } from '@/composables/useRestCurtain'
import { useMediaQuery } from '@/composables/useMediaQuery'
import { useSessionAutoSpeakSettings } from '@/composables/useSessionAutoSpeakSettings'
import { useGameUiFeedback } from '@/composables/useGameUiFeedback'
import { useGameInteractionState } from '@/composables/useGameInteractionState'
import { useGameSessionLifecycle } from '@/composables/useGameSessionLifecycle'
import { useGameCommandFlow } from '@/composables/useGameCommandFlow'
import { useGameProgressState } from '@/composables/useGameProgressState'
import { useSceneArrivalCurtain } from '@/composables/useSceneArrivalCurtain'
import { refreshUser } from '@/store/auth'
import { exitDisplayName as exitNameOf } from '@/utils/exitLabel'
import { audioService } from '@/services/audioService'
import { waitForSpeechToFinish } from '@/services/speechWait'
import { useListeningMode, useListeningShortcut } from '@/composables/useListeningMode'
import { type GameSettings } from '@/services/gameViewService'
import { GIVE_TO_PREFIX, OPEN_COMPANION_SHEET_PREFIX, QUANTITY_PREFIX, RECRUIT_PREFIX, TIME_SKIP_PREFIX, gameCommandService, quantityCommand, type QuantityRequest } from '@/services/gameCommandService'
import DropQuantityModal from '@/components/game/DropQuantityModal.vue'
import { gameActionService } from '@/services/gameActionService'
import type { SessionCheckpoint } from '@/types'
import type { SheetTabId } from '@/components/game/sheet/types'
import { closedNote, exitTargetInfo } from '@/components/game/immersive/tabs/exitTarget'

const props = defineProps<{
  id: string
}>()

const router = useRouter()
const route = useRoute()
/** The action bar's pages share one full-screen dialog; each flag is a view of its open page. */
const gameHub = useGameHub()
const showSheet = gameHub.flag('hero')
/** Tab the hero dialog opens on (the hero portrait asks for 'hero'); null keeps the last tab. */
const sheetInitialTab = ref<SheetTabId | null>(null)
/** Whose page the hero dialog opens on: the protagonist or the active companion. */
const sheetInitialSubject = ref<'hero' | 'companion'>('hero')
const sheetDirty = ref(false)
const showMap = gameHub.flag('map')

/** Fast travel chosen on the map: close it and walk the route as one player message. */
async function handleFastTravel(sceneId: string, minutes?: number): Promise<void> {
  showMap.value = false
  const regionInfo = resolveRegionTransition(sceneId)
  sceneTransitionTarget.value = {
    label: 'Fast Travel',
    targetSceneName: resolveSceneName(sceneId) || 'New Location',
    targetSceneId: sceneId,
    targetSceneImage: resolveSceneImage(sceneId),
    travelMinutes: minutes && minutes > 0 ? minutes : null,
    ...regionInfo,
  }
  try {
    await sendMessage(`/fast_travel ${sceneId}`)
  } catch (error: unknown) {
    addNotification(error instanceof Error ? error.message : 'Failed to travel.', 'error')
  } finally {
    sceneTransitionTarget.value = null
  }
}
const showQuests = gameHub.flag('quests')
const isQuestTrackerHidden = ref(localStorage.getItem('tw_quest_tracker_hidden') === 'true')
watch(isQuestTrackerHidden, (val) => {
  localStorage.setItem('tw_quest_tracker_hidden', val ? 'true' : 'false')
})
const showDebugLog = ref(false)
const showNoteModal = ref(false)
const isSavingNote = ref(false)
const showChroniclesModal = gameHub.flag('log')
const showRestoreConfirmModal = ref(false)
const showExitModal = ref(false)
const handleExitSession = () => {
  showExitModal.value = false
  goBack()
}
const isLoadingCheckpoints = ref(false)
const restoringCheckpointId = ref<string | null>(null)
const checkpoints = ref<SessionCheckpoint[]>([])
const pendingRestoreCheckpoint = ref<SessionCheckpoint | null>(null)
const showContainerModal = ref(false)
const showUnlockModal = ref(false)
const unlockModalContainer = ref<any>(null)
const unlockModalBusy = ref(false)
const unlockModalError = ref('')
const containerBusy = ref(false)
const containerCodeBusy = ref(false)
const showTextLogModal = ref(false)
const isTakingTextLog = ref(false)
const activeTextLog = ref<{
  id: string
  title: string
  format: string
  content: string
  imageUrl?: string | null
  rawEntity?: any
} | null>(null)
const activeContainer = ref<{
  id: string
  name: string
  items: any[]
  imageUrl?: string | null
  /** Containers standing in the scene accept items from the inventory. */
  canPut?: boolean
} | null>(null)
const activeCodeContainer = ref<{ id: string; name: string; source: 'scene' | 'inventory' } | null>(null)
const awaitingContainerCodeInput = ref(false)
const dialogPanel = ref<any>(null)

// --- Switch unlock modal state ---
const showSwitchUnlockModal = ref(false)
const switchUnlockModalEntity = ref<any>(null)
const switchUnlockTargetState = ref('')
const switchUnlockBusy = ref(false)
const switchUnlockError = ref('')
const showSwitchStateModal = ref(false)   // primary state-picker modal

const showExitUnlockModal = ref(false)
const exitUnlockModalTarget = ref<any>(null)
const exitUnlockBusy = ref(false)
const exitUnlockError = ref('')
const exitTraversalBusy = ref<string>('')
const sceneTransitionTarget = ref<{
  label: string
  targetSceneName: string
  targetSceneId: string
  targetSceneImage?: string | null
  isRegionChange?: boolean
  targetRegionName?: string | null
  travelMinutes?: number | null
  travelLabel?: string | null
} | null>(null)

const saveSessionNote = async (note: string) => {
  isSavingNote.value = true
  try {
    await api.updateSession(props.id, { status_note: note })
    statusNote.value = note
    addNotification('Session note updated.', 'success')
    showNoteModal.value = false
  } catch (err) {
    addNotification('Failed to update session note.', 'error')
  } finally {
    isSavingNote.value = false
  }
}

const showSettingsModal = ref(false)
const settingsInitialTab = ref<SettingsTabId>('memory')
const showMemoriesModal = gameHub.flag('memories')
const isSavingSettings = ref(false)

const skinPreference = computed(() => skinPreferenceOf(sheet.value?.ui_skin))
const { textDensity } = useTextDensity()
const { textScale } = useTextScale()
const { sceneSidebarEnabled } = useSceneSidebar()
const { readingHelpEnabled, myLanguage } = useReadingHelp()
const autoSkin = computed(() => resolveSkin('auto', sheet.value?.ui_theme, sheet.value?.adventure_tone))
const autoSkinReason = computed(() => describeAutoSkin(sheet.value?.ui_theme, sheet.value?.adventure_tone))
provideDialogSkin(useSheetSkin(() => sheet.value))

const openSettingsModal = (tab: SettingsTabId = 'memory') => {
  settingsInitialTab.value = tab
  showSettingsModal.value = true
}

const saveSessionSettings = async (payload: SessionSettingsPayload) => {
  isSavingSettings.value = true
  const ttsAutoSpeak = applyAutoSpeakSettings(payload.autoSpeakSettings, payload.autoSpeech)
  language.value = payload.language
  readingHelpEnabled.value = payload.readingHelp
  myLanguage.value = payload.myLanguage
  textDensity.value = payload.density
  textScale.value = payload.textScale
  sceneSidebarEnabled.value = payload.sceneSidebar
  // The save click is a user gesture, so this is the moment to unlock audio playback.
  if (payload.autoSpeech !== audioService.autoSpeechEnabled.value) {
    audioService.toggleAutoSpeech()
  }

  try {
    await api.updateSession(props.id, {
      max_memory_turns: payload.turns,
      enable_history_compression: payload.enableCompression,
      narration_style: payload.narrationStyle,
      ui_skin: payload.skin,
      tts_auto_speak: ttsAutoSpeak,
      ...(sheet.value?.npc_chatter?.available ? { npc_chatter: payload.npcChatter } : {}),
      silent_protagonist: payload.silentProtagonist,
    })
    if (sheet.value) {
      sheet.value.tts_auto_speak = ttsAutoSpeak
      if (sheet.value.npc_chatter?.available) {
        sheet.value.npc_chatter = { ...sheet.value.npc_chatter, enabled: payload.npcChatter }
      }
      sheet.value.max_memory_turns = payload.turns
      sheet.value.enable_history_compression = payload.enableCompression
      sheet.value.narration_style = payload.narrationStyle
      sheet.value.ui_skin = payload.skin
      sheet.value.silent_protagonist = payload.silentProtagonist
    }
    addNotification('Session settings updated.', 'success')
    showSettingsModal.value = false
  } catch (err) {
    addNotification('Failed to update session settings.', 'error')
  } finally {
    isSavingSettings.value = false
  }
}
const { notifications, removeNotification, addNotification } = useNotifications()
const gameSettings = ref<GameSettings>({})

const {
  sheet,
  status,
  messages,
  statusNote,
  adventureImage,
  entities,
  mapData,
  nodes,
  npcMetadata,
  currentSceneImage,
  quests,
  activeSequence,
  awards,
  combat,
  isCompleted,
  inputLocked,
  pendingTerminalEpilogue,
  pendingDialog,
  dialogLine,
  dialogChoiceBusy,
  cutscene,
  audio,
  promptSuggestions,
  worldMemories,
  statusText,
  debugLogs,
  inventoryGlow,
  mapGlow,
  questGlow,
  isCheckpointSaving,
  isSceneTransitioning: socketIsSceneTransitioning,
  dynamicInterlude,
  sceneArrival,
  restScene,
  generatorProposal,
  showGeneratorModal,
  openGeneratorModal,
  closeGeneratorModal,
  connect,
  disconnect,
  haltActiveOperations,
  refreshSession,
  sendMessage,
  emitSystemMessage,
  createTerminalEpilogue,
  turnError,
  retryLastAction,
  cancelTurnError,
  isLegacyFormat,
  language,
  hasOlderMessages,
  sequenceTitles,
  sequenceDetails,
  loadOlderMessages,
} = useGameSocket()

// Set from showCombatDialog further down: a lost fight is shown before the outcome cut-scene and ending.
const combatDialogOpen = ref(false)
// A rest passes over the whole screen; speech, cut-scenes and the ending wait for it.
const prefersReducedMotion = useMediaQuery('(prefers-reduced-motion: reduce)')
const restCurtain = useRestCurtain(restScene, prefersReducedMotion)
// The player's own playlists (docs/specs/player_music.md) fill gaps in, or replace, the adventure's audio.
const playerMusic = usePlayerMusic(audio, combatDialogOpen)
// Cut-scenes (adventure intro/win/game-over, chapter intro, tw.cutscene.play): shown once; their track replaces the scene audio.
const cutscenePlayer = useCutscenePlayer(cutscene, () => props.id, playerMusic.effectiveAudio, computed(() => combatDialogOpen.value || restCurtain.isActive.value))
const gameAudio = useGameAudio(cutscenePlayer.effectiveAudio, { onTrackEnded: playerMusic.trackEnded })
const { activeSkin: cutsceneSkin, skinStyle: cutsceneSkinStyle } = useSheetSkin(() => sheet.value)
const { muted: audioMuted, playerVolume: audioVolume, hasAudio, isGenerating: isAudioGenerating, lastError: audioError, isPlaying: isAudioPlaying } = gameAudio
const { autoSpeakSettings, applyAutoSpeakSettings } = useSessionAutoSpeakSettings(sheet)

// Scene changes without an exit (script teleport, GM move) get the travel curtain too.
const { arrivalTarget, isArriving } = useSceneArrivalCurtain(
  sceneArrival,
  (sceneId) => resolveSceneName(sceneId),
  (sceneId) => resolveSceneImage(sceneId),
)

const showLegacyFormatWarning = ref(true)

if (import.meta.env.DEV) {
  ;(window as any).__openGeneratorModal = openGeneratorModal
}

const displayAdventureTitle = computed(() => {
  return sheet.value?.adventure_title || (route.query.title as string) || 'your adventure'
})

const isNewSession = computed(() => {
  return route.query.is_new === 'true'
})

const loadSessionCheckpoints = async () => {
  isLoadingCheckpoints.value = true
  try {
    checkpoints.value = await api.listSessionCheckpoints(props.id)
  } catch (error) {
    addNotification('Failed to load Chronicles timeline.', 'error')
  } finally {
    isLoadingCheckpoints.value = false
  }
}

const openChroniclesModal = async () => {
  showChroniclesModal.value = true
  await loadSessionCheckpoints()
}

const restoreCheckpoint = (checkpoint: SessionCheckpoint) => {
  pendingRestoreCheckpoint.value = checkpoint
  showRestoreConfirmModal.value = true
}

const closeRestoreConfirmModal = () => {
  if (restoringCheckpointId.value) return
  showRestoreConfirmModal.value = false
  pendingRestoreCheckpoint.value = null
}

const confirmRestoreCheckpoint = async () => {
  const checkpoint = pendingRestoreCheckpoint.value
  if (!checkpoint) return

  restoringCheckpointId.value = checkpoint.id
  try {
    haltActiveOperations()
    audioService.stop()
    const result = await api.restoreSessionCheckpoint(props.id, checkpoint.id)
    await connect(props.id)
    await loadSessionCheckpoints()
    showRestoreConfirmModal.value = false
    pendingRestoreCheckpoint.value = null
    addNotification(`Timeline restored. Removed ${result.deleted_messages} future messages.`, 'success')
  } catch (error) {
    addNotification('Failed to restore checkpoint timeline.', 'error')
  } finally {
    restoringCheckpointId.value = null
  }
}

const {
  trackedQuestId,
  clockTick,
  gameTime,
  setTrackedQuest,
} = useGameProgressState({
  sheet,
  quests,
  status,
  isCompleted,
  pendingTerminalEpilogue,
  gameSettings,
  createTerminalEpilogue,
  refreshUser,
  holdEnding: computed(() => combatDialogOpen.value || restCurtain.isActive.value || cutscenePlayer.isBlocking.value),
})

const trackedQuest = computed(() => quests.value?.find(q => q.id === trackedQuestId.value))

watch(trackedQuestId, (newId) => {
  if (newId) {
    isQuestTrackerHidden.value = false
  }
})

// Regions the author built after this session started are offered once.
const regionExpansion = useRegionExpansion(() => props.id, () => connect(props.id))

onMounted(() => {
  // Re-fetch config so in-game controls (e.g. TTS) reflect the latest server-side settings,
  // even if the user changed them after the initial app mount.
  void refreshConfig()
  void regionExpansion.offer()
})

onBeforeUnmount(() => {
  void listening.stop()
  audioService.stop()
})

const activeActionId = ref<string | null>(null)
const isPassRunning = computed(() => status.value === 'loading')
/** The story feed with the open dialog's line at its end; the options follow below it. */
const feedMessages = computed(() =>
  dialogLine.value && status.value !== 'game_over' ? [...messages.value, dialogLine.value] : messages.value)
const isDialogOpen = computed(() => !!pendingDialog.value && status.value !== 'game_over')
const isChoicePanelOpen = computed(() => isDialogOpen.value && !isPassRunning.value && !sheet.value?.agent_active)

// Inline prompts (containers, locks, switches, readables) at the end of the story feed: one at a time.
const showCombinePanel = ref(false)
const combineSeedItem = ref<any>(null)
const { showGivePanel, giveTarget, giveBusy, openGivePanel, closeGivePanel, submitGive } = useGivePanel({
  npcs: () => npcs.value,
  sendMessage,
  beforeOpen: () => {
    closeInlinePrompts()
    closeSheetForInlinePrompt()
  },
})
const {
  showRecruitPanel, recruitTarget, recruitBusy, openRecruitPanel, closeRecruitPanel, submitRecruit,
} = useRecruitPanel({
  npcs: () => npcs.value,
  sendMessage,
  beforeOpen: () => {
    closeInlinePrompts()
    closeSheetForInlinePrompt()
  },
})
const { showRestPanel, openRestPanel, closeRestPanel, submitRest } = useRestPanel({
  canRest: () => Boolean(sheet.value?.can_rest),
  sendMessage,
  beforeOpen: () => {
    closeInlinePrompts()
    closeSheetForInlinePrompt()
  },
})
const { timeSkipItem, openTimeSkip, closeTimeSkip, submitTimeSkip } = useTimeSkipPanel({
  items: () => [...(entities.value || []), ...inventoryItems.value],
  sendMessage,
  beforeOpen: () => {
    closeInlinePrompts()
    closeSheetForInlinePrompt()
  },
})
const isInlinePromptOpen = computed(() => showUnlockModal.value || showExitUnlockModal.value
  || showSwitchStateModal.value || showSwitchUnlockModal.value || showTextLogModal.value
  || showContainerModal.value || showCombinePanel.value || showGivePanel.value || showRecruitPanel.value
  || showRestPanel.value || timeSkipItem.value !== null)
const closeInlinePrompts = (): void => {
  showContainerModal.value = false
  showCombinePanel.value = false
  closeGivePanel()
  closeRecruitPanel()
  closeRestPanel()
  closeTimeSkip()
  showUnlockModal.value = false
  showExitUnlockModal.value = false
  showSwitchStateModal.value = false
  showSwitchUnlockModal.value = false
  showTextLogModal.value = false
}
/** Opening a prompt from the character sheet: the sheet would cover the story feed. */
const closeSheetForInlinePrompt = (): void => {
  if (!showSheet.value) return
  showSheet.value = false
  if (sheetDirty.value) handleSheetChanged()
}
/** Set by a prompt whose own action starts a turn (Combine or Container Switch): it stays open. */
const keepPromptOnTurn = ref<'combine' | 'container' | null>(null)

// The hovered element usually disappears when a turn starts (tab switch, item taken) without a
// mouseleave event, which would leave its tooltip floating over the story and the choice dialog.
// Unlock attempts never start a turn, so a new turn means the player moved on: drop the open
// inline prompts instead of keeping them pinned below the new story entries.
watch(status, (current, previous) => {
  if (current === 'loading' || current === 'connecting') {
    hoveredEntity.value = null
  }
  const isTurnStarting = (current === 'connecting' && previous !== 'connecting') ||
                         (current === 'loading' && previous !== 'loading')
  if (!isTurnStarting) return
  hoveredEntity.value = null
  const keep = keepPromptOnTurn.value
  keepPromptOnTurn.value = null
  const keepCombine = keep === 'combine' && showCombinePanel.value
  const keepContainer = keep === 'container' && showContainerModal.value
  closeInlinePrompts()
  showCombinePanel.value = keepCombine
  showContainerModal.value = keepContainer
})
// Same for inline prompts: opening one switches to the story tab under the cursor, and closing
// one removes the tiles that may still be hovered.
watch(isInlinePromptOpen, () => {
  hoveredEntity.value = null
})
const isTurnInputBlocked = computed(() => inputLocked.value || isPassRunning.value || isDialogOpen.value)
// Listening mode: NPCs present keep talking; each step waits until the last one was read aloud.
const listening = useListeningMode({
  sendMessage,
  canListen: () => status.value === 'connected' && !isTurnInputBlocked.value && !combat.value?.active,
  listenPossible: () => sheet.value?.npc_chatter?.listen_possible !== false,
})
// While listening, every other player input stays locked until the player switches it off.
const isActionInputBlocked = computed(() => isTurnInputBlocked.value || listening.active.value)
const listenAvailable = computed(() => sheet.value?.npc_chatter?.listen_possible !== false && !sheet.value?.agent_active)
useListeningShortcut(listening, () => listenAvailable.value && status.value === 'connected'
  && !isTurnInputBlocked.value && !combat.value?.active)
/** The listen button: without two characters who can talk here it says why nothing starts. */
function toggleListening(): void {
  if (!listening.active.value && !listenAvailable.value) {
    addNotification('There is nobody to listen to here: it takes two characters who can talk with each other.', 'info')
    return
  }
  listening.toggle()
}

const dialogChoiceError = ref('')

// The die of a risky answer rolls before the story and its speech go on.
const { roll: dialogRoll, showRoll: showDialogRoll, finishRoll: finishDialogRoll } = useCheckRoll()

/** Sends the player's answer to a script-opened choice dialog, then reloads the story. */
const handleDialogChoice = async (index: number): Promise<void> => {
  const dialog = pendingDialog.value
  if (!dialog || dialogChoiceBusy.value) return
  dialogChoiceBusy.value = true
  dialogChoiceError.value = ''
  // The panel keeps its key presses to itself, so the first one after a page load unlocks audio here.
  audioService.unlock()
  const label = dialog.options.find((option) => option.index === index)?.label
  // Only answers in a conversation are spoken; the buttons of a control panel are not speech.
  if (dialog.line && label) speakDialogChoice(label)
  let continueStory = false
  try {
    const result = await api.chooseDialogOption(props.id, dialog.id, index, language.value)
    continueStory = Boolean(result?.continue_story)
    if (result?.check) await showDialogRoll(result.check)
  } catch (error: any) {
    dialogChoiceError.value = error?.message || 'Your choice could not be applied.'
  } finally {
    await refreshSession(true)
    dialogRoll.value = null
    dialogChoiceBusy.value = false
  }
  if (continueStory) await continueStoryAfterSpeech()
}

/**
 * The handler queued a follow-up beat (tw.story.direct(..., after=...)). It is played once the
 * lines that led to it have been read aloud, so a character entering in that beat does not show
 * up while the previous lines are still being spoken.
 */
const continueStoryAfterSpeech = async (): Promise<void> => {
  const idle = (): boolean => status.value === 'connected' && !isDialogOpen.value
  await waitForSpeechToFinish(idle)
  // The player acted meanwhile: that turn's narration runs the waiting callback instead.
  if (idle()) await sendMessage('/continue_story')
}

const handleEntityClick = async (entity: any) => {
  if (isActionInputBlocked.value) return
  if (activeActionId.value) {
    const { command, errorMessage } = gameCommandService.resolveEntityActionCommand(activeActionId.value, entity)

    if (errorMessage) {
      addNotification(errorMessage, 'error')
      activeActionId.value = null
      return
    }

    activeActionId.value = null
    if (command) {
      await handlePlayerInput(command)
    }
  } else {
    if (isDedicatedSwitch(entity)) {
      openSwitchStateModal(entity)
      return
    }

    if (isReadableEntity(entity)) {
      await openTextLogFromEntity(entity)
      return
    }

    if (isContainerEntity(entity)) {
      openContainerFromEntity(entity)
      return
    }

    // Default behavior for click: pick up portable items, look at everything else (this also
    // fires the entity's on_interact triggers, e.g. a bolted-down bomb's choice dialog).
    if (gameCommandService.shouldAutoTakeOnEntityClick(entity)) {
      await handleTakeDirect(entity)
      return
    }
    if (openTimeSkip(entity)) return
    // A plain NPC click only prefills "/say to <name>:" in the input (ImmersiveGameView).
    if (String(entity?.entity_type || '').toUpperCase() === 'NPC') return
    const target = entity?.name || entity?.id
    if (target) {
      await handlePlayerInput(`/inspect ${target}`)
    }
  }
}

/** Inventory click on a carried switch: close the sheet and open the state picker. */
const handleFlipInventorySwitch = (item: any): void => {
  if (isActionInputBlocked.value) return
  closeSheetForInlinePrompt()
  openSwitchStateModal(item)
}

/** Inventory click on an item without its own action: close the sheet and look at it. */
const handleInspectInventoryItem = async (item: any): Promise<void> => {
  const target = item?.name || item?.id
  if (!target || isActionInputBlocked.value) return
  showSheet.value = false
  if (sheetDirty.value) handleSheetChanged()
  await handlePlayerInput(`/inspect ${target}`)
}

const CONTAINER_OPEN_PREFIX = '[OPEN_CONTAINER] '
const TEXT_LOG_OPEN_PREFIX = '[OPEN_TEXT_LOG] '
const PREFILL_SAY_TO_PREFIX = '[PREFILL_SAY_TO] '
const FLIP_SWITCH_PREFIX = '[FLIP_SWITCH] '
const COMBINE_WITH_PREFIX = '[COMBINE_WITH] '
const quantityRequest = ref<QuantityRequest | null>(null)

const confirmQuantity = async (count: number) => {
  const request = quantityRequest.value
  quantityRequest.value = null
  if (!request) return
  sheetDirty.value = true
  await gameActionService.sendIfUnlocked(isActionInputBlocked.value, sendMessage, quantityCommand(request, count))
}

/** Opens the combine workbench with the item (inventory or scene) matching the hint on it. */
const openCombinePanel = (hint: string): boolean => {
  const normalized = String(hint || '').trim().toLowerCase()
  const matches = (entry: any) => [entry?.id, entry?.name].some(value => String(value || '').toLowerCase() === normalized)
  const item = [...(inventoryItems.value || []), ...(items.value || [])].find(matches)
  if (!item) return false
  closeInlinePrompts()
  closeSheetForInlinePrompt()
  combineSeedItem.value = item
  showCombinePanel.value = true
  return true
}

/** Deterministic crafting: the engine checks the exact ingredient set (no GM involved). */
const handleCombineSubmit = async (itemIds: string[]): Promise<void> => {
  if (itemIds.length < 2 || isActionInputBlocked.value) return
  keepPromptOnTurn.value = 'combine'
  await sendMessage(`/craft ${itemIds.join(' | ')}`)
}

const isSwitchEntity = (entity: any): boolean => isDedicatedSwitch(entity)

const updateLocalSwitchState = (entityId: string, nextState: string): void => {
  const target = entityId.toLowerCase()
  const match = (e: any) => String(e?.id || '').toLowerCase() === target
  const sceneEntity = (entities.value || []).find(match)
  if (sceneEntity) sceneEntity.switch_state = nextState
  const invItem = (sheet.value?.inventory || []).find(match)
  if (invItem) invItem.switch_state = nextState
  for (const eqItem of Object.values(sheet.value?.equipment || {})) {
    if (eqItem && match(eqItem)) (eqItem as any).switch_state = nextState
  }
}

const resolveSwitchTransitions = (entity: any): { transitions: any[]; initialState: string } => {
  let metadata: any = entity?.metadata_json
  if (typeof metadata === 'string') {
    try { metadata = JSON.parse(metadata) } catch { metadata = {} }
  }
  if (!metadata || typeof metadata !== 'object') metadata = {}

  // Prefer nested form (metadata.switch.transitions) but fall back to flat
  // (metadata.switch_transitions / entity.switch_transitions) for compatibility.
  const nested = (metadata.switch && typeof metadata.switch === 'object') ? metadata.switch : {}
  const transitions = (Array.isArray(nested.transitions) && nested.transitions.length > 0)
    ? nested.transitions
    : (Array.isArray(metadata.switch_transitions) ? metadata.switch_transitions
      : (Array.isArray(entity?.switch_transitions) ? entity.switch_transitions : []))
  const initialState = String(nested.initial_state || metadata.switch_initial_state || entity?.switch_initial_state || '').trim().toUpperCase()

  return { transitions, initialState }
}

const getSwitchTransitionGates = (entity: any, targetState: string): { code: string; item: string; rule: string } => {
  const { transitions, initialState } = resolveSwitchTransitions(entity)
  const configuredCurrent = String(entity?.switch_state || initialState || '').trim().toUpperCase()
  const targetUpper = String(targetState || '').trim().toUpperCase()

  let exactMatch: any = null
  let wildcardMatch: any = null
  for (const t of transitions) {
    if (!t || typeof t !== 'object') continue
    const fromVal = String(t.from || t.from_state || '').trim().toUpperCase()
    const toVal = String(t.to || t.to_state || '').trim().toUpperCase()
    if (!toVal || toVal !== targetUpper) continue
    if (fromVal) {
      if (fromVal === configuredCurrent) {
        exactMatch = t
        break
      }
    } else if (!wildcardMatch) {
      wildcardMatch = t
    }
  }
  const trans = exactMatch || wildcardMatch || null

  const gates = (trans?.gates && typeof trans.gates === 'object') ? trans.gates : {}
  return {
    code: String(gates.code || '').trim(),
    item: String(gates.item || gates.required_item || '').trim(),
    rule: String(gates.rule || gates.required_rule || '').trim(),
  }
}

/** Opens the primary state-picker modal for a switch entity. */
const openSwitchStateModal = (entity: any): void => {
  closeInlinePrompts()
  switchUnlockModalEntity.value = entity
  switchUnlockError.value = ''
  showSwitchStateModal.value = true
}

/**
 * Called when the player selects a target state in SwitchStatePanel.
 * If a gate (code/item/rule) exists, opens SwitchUnlockPanel.
 * Otherwise sends the /switch command directly.
 */
const handleSwitchStateSelect = (targetState: string): void => {
  const entity = switchUnlockModalEntity.value
  if (!entity) return

  showSwitchStateModal.value = false

  const gates = getSwitchTransitionGates(entity, targetState)
  if (gates.code || gates.item || gates.rule) {
    switchUnlockTargetState.value = targetState
    switchUnlockError.value = ''
    showSwitchUnlockModal.value = true
    return
  }

  // No gate — send the /switch command directly
  void sendMessage(`/switch "${entity.name}" ${targetState}`)
}

const handleSwitchFlipCodeSubmit = async (code: string) => {
  if (!switchUnlockModalEntity.value || switchUnlockBusy.value) return
  const entityId = String(switchUnlockModalEntity.value.id || '').trim()
  if (!entityId) return

  switchUnlockBusy.value = true
  switchUnlockError.value = ''
  try {
    const result = await api.flipSwitchWithCode(props.id, entityId, switchUnlockTargetState.value, code)
    // Update the local entity, inventory, and equipped state immediately
    updateLocalSwitchState(entityId, result.switch_state)
    addNotification(`${switchUnlockModalEntity.value.name || 'Switch'} flipped to ${result.switch_state}.`, 'success')
    showSwitchUnlockModal.value = false
    switchUnlockModalEntity.value = null
    switchUnlockTargetState.value = ''
    if (showContainerModal.value) {
      await refreshSession(true)
    }
  } catch (error: any) {
    switchUnlockError.value = error?.message || 'Incorrect code. The switch does not move.'
  } finally {
    switchUnlockBusy.value = false
  }
}

const handleSwitchFlipItemSubmit = async (itemId: string) => {
  if (!switchUnlockModalEntity.value || switchUnlockBusy.value) return
  const entityId = String(switchUnlockModalEntity.value.id || '').trim()
  if (!entityId) return

  switchUnlockBusy.value = true
  switchUnlockError.value = ''
  try {
    const result = await api.flipSwitchWithItem(props.id, entityId, switchUnlockTargetState.value, itemId)
    updateLocalSwitchState(entityId, result.switch_state)
    addNotification(`${switchUnlockModalEntity.value.name || 'Switch'} flipped to ${result.switch_state}.`, 'success')
    showSwitchUnlockModal.value = false
    switchUnlockModalEntity.value = null
    switchUnlockTargetState.value = ''
    if (showContainerModal.value) {
      await refreshSession(true)
    }
  } catch (error: any) {
    switchUnlockError.value = error?.message || 'Failed to activate the switch with this item.'
  } finally {
    switchUnlockBusy.value = false
  }
}

const isContainerEntity = (entity: any): boolean => {
  if (!entity) return false
  return ['CONTAINER', 'CONTAINER_SWITCH'].includes(String(entity.item_type || '').toUpperCase())
}

const isContainerLocked = (container: any): boolean => {
  if (!isContainerEntity(container)) return false

  let metadata = container?.metadata_json || {}
  if (typeof metadata === 'string') {
    try {
      metadata = JSON.parse(metadata)
    } catch {
      metadata = {}
    }
  }

  const code = String(container?.code_to_unlock || metadata?.code_to_unlock || '').trim()
  const item = String(container?.item_to_unlock || metadata?.item_to_unlock || '').trim()
  const rule = String(container?.rule_to_unlock || metadata?.rule_to_unlock || '').trim()

  const hasUnlockRequirements = Boolean(code || item || rule)

  if (hasUnlockRequirements) {
    if (container?.locked === false) {
      return false
    }
    return true
  }

  return container?.locked === true || metadata?.locked === true
}

const markContainerUnlockedLocally = (containerId: string) => {
  const normalized = String(containerId || '').trim().toLowerCase()
  if (!normalized) return

  const updateLock = (entry: any) => {
    if (!entry || String(entry.id || '').toLowerCase() !== normalized) return
    entry.locked = false
    const metadata = (entry.metadata_json && typeof entry.metadata_json === 'object') ? { ...entry.metadata_json } : {}
    metadata.locked = false
    entry.metadata_json = metadata
  }

  for (const entry of (entities.value || [])) updateLock(entry)
  for (const entry of (inventoryItems.value || [])) updateLock(entry)
}

const isReadableEntity = (entity: any): boolean => {
  if (!entity) return false
  const itemType = String(entity.item_type || entity.metadata_json?.item_type || '').toUpperCase()
  if (itemType === 'READABLE') return true
  const metadata = (entity.metadata_json && typeof entity.metadata_json === 'object') ? entity.metadata_json : {}
  return Boolean(entity.text_log_content || metadata.text_log_content)
}

const extractTextLogPayload = (entity: any) => {
  const metadata = (entity?.metadata_json && typeof entity.metadata_json === 'object') ? entity.metadata_json : {}
  // No cut here: the editor and backend already cap readable texts at 1000 characters.
  const content = String(
    entity?.text_log_content ||
    metadata.text_log_content ||
    entity?.description ||
    ''
  ).trim()
  const format = String(entity?.text_log_format || metadata.text_log_format || 'DOCUMENT').trim().toUpperCase()
  return {
    id: String(entity?.id || ''),
    title: String(entity?.name || entity?.id || 'Text Log'),
    format: ['DOCUMENT', 'SCROLL', 'BOOK', 'SIGN'].includes(format) ? format : 'DOCUMENT',
    content,
    imageUrl: entity?.image_url || null,
    rawEntity: entity,
  }
}

const openTextLogFromEntity = async (entity: any) => {
  const payload = extractTextLogPayload(entity)
  closeInlinePrompts()
  closeSheetForInlinePrompt()
  activeTextLog.value = payload
  showTextLogModal.value = true

  if (!payload.id) {
    return
  }

  try {
    await api.markTextLogRead(props.id, payload.id)
    entity.is_read = true
  } catch {
    addNotification('Could not persist read status for this text log.', 'error')
  }
}

const closeTextLogModal = () => {
  showTextLogModal.value = false
  activeTextLog.value = null
}

const findItemById = (id: string): any | null => {
  if (!id) return null
  const foundInScene = (entities.value || []).find((entry: any) => String(entry.id || '').toLowerCase() === id.toLowerCase())
  if (foundInScene) return foundInScene
  const foundInInventory = (inventoryItems.value || []).find((entry: any) => String(entry?.id || '').toLowerCase() === id.toLowerCase())
  return foundInInventory || null
}

const normalizeContainerItems = (rawItems: any[]): any[] => {
  const result: any[] = []
  for (const entry of rawItems || []) {
    if (entry && typeof entry === 'object') {
      result.push(entry)
      continue
    }

    if (typeof entry === 'string') {
      const resolved = findItemById(entry)
      result.push(resolved || { id: entry, name: entry, item_type: 'PICKABLE' })
    }
  }
  return result
}

const activeContainerEntity = computed(() => {
  const id = String(activeContainer.value?.id || '').trim().toLowerCase()
  if (!id) return null
  return (
    (entities.value || []).find((entry: any) => String(entry.id || '').toLowerCase() === id) ||
    (inventoryItems.value || []).find((entry: any) => String(entry?.id || '').toLowerCase() === id) ||
    null
  )
})

watch(
  () => entities.value,
  () => {
    if (!showContainerModal.value || !activeContainer.value) return
    const updated = activeContainerEntity.value
    if (updated && Array.isArray(updated.inventory)) {
      activeContainer.value = {
        ...activeContainer.value,
        items: normalizeContainerItems(updated.inventory),
      }
    }
  },
  { deep: true },
)

const handleContainerSwitchStateSelect = (targetState: string): void => {
  const entity = activeContainerEntity.value
  if (!entity || isActionInputBlocked.value) return

  const gates = getSwitchTransitionGates(entity, targetState)
  if (gates.code || gates.item || gates.rule) {
    switchUnlockModalEntity.value = entity
    switchUnlockTargetState.value = targetState
    switchUnlockError.value = ''
    showSwitchUnlockModal.value = true
    return
  }

  keepPromptOnTurn.value = 'container'
  void sendMessage(`/switch "${entity.name}" ${targetState}`)
}

const openContainerFromEntity = (entity: any): boolean => {
  if (!isContainerEntity(entity)) return false
  if (isContainerLocked(entity)) {
    activeCodeContainer.value = {
      id: String(entity.id || entity.name || '').trim(),
      name: String(entity.name || entity.id || 'Container'),
      source: 'scene',
    }
    closeInlinePrompts()
    unlockModalContainer.value = entity
    unlockModalError.value = ''
    showUnlockModal.value = true
    return false
  }

  closeInlinePrompts()
  activeContainer.value = {
    id: String(entity.id || entity.name || '').trim(),
    name: String(entity.name || entity.id || 'Container'),
    items: normalizeContainerItems(entity.inventory || []),
    imageUrl: entity.image_url || null,
    canPut: true,
  }
  showContainerModal.value = true
  return true
}

const openContainerFromInventoryItem = (item: any): boolean => {
  if (!isContainerEntity(item)) return false
  if (isContainerLocked(item)) {
    activeCodeContainer.value = {
      id: String(item.id || item.name || '').trim(),
      name: String(item.name || item.id || 'Container'),
      source: 'inventory',
    }
    closeInlinePrompts()
    closeSheetForInlinePrompt()
    unlockModalContainer.value = item
    unlockModalError.value = ''
    showUnlockModal.value = true
    return false
  }

  closeInlinePrompts()
  closeSheetForInlinePrompt()
  activeContainer.value = {
    id: String(item.id || item.name || '').trim(),
    name: String(item.name || item.id || 'Container'),
    items: normalizeContainerItems(item.inventory || []),
    imageUrl: item.image_url || null,
  }
  showContainerModal.value = true
  return true
}

const handleUnlockCodeSubmit = async (code: string) => {
  if (!unlockModalContainer.value || unlockModalBusy.value) return
  const containerId = String(unlockModalContainer.value.id || '').trim()
  if (!containerId) return

  unlockModalBusy.value = true
  unlockModalError.value = ''
  try {
    await api.unlockContainerWithCode(props.id, containerId, code)
    markContainerUnlockedLocally(containerId)
    addNotification(`${unlockModalContainer.value.name || 'Container'} unlocked.`, 'success')
    
    const source = activeCodeContainer.value?.source
    showUnlockModal.value = false
    unlockModalContainer.value = null
    clearContainerCodeState()
    
    if (source === 'scene') {
      const container = (items.value || []).find((entry: any) => String(entry.id || '').trim().toLowerCase() === containerId.toLowerCase())
      if (container) openContainerFromEntity(container)
    } else {
      const container = (inventoryItems.value || []).find((entry: any) => String(entry.id || '').trim().toLowerCase() === containerId.toLowerCase())
      if (container) openContainerFromInventoryItem(container)
    }
  } catch (error: any) {
    unlockModalError.value = error?.message || "The lock gives a mocking click. That code won't open this container."
  } finally {
    unlockModalBusy.value = false
  }
}

const handleUnlockItemSubmit = async (itemId: string) => {
  if (!unlockModalContainer.value || unlockModalBusy.value) return
  const containerId = String(unlockModalContainer.value.id || '').trim()
  if (!containerId) return

  unlockModalBusy.value = true
  unlockModalError.value = ''
  try {
    await api.unlockContainerWithItem(props.id, containerId, itemId)
    markContainerUnlockedLocally(containerId)
    addNotification(`${unlockModalContainer.value.name || 'Container'} unlocked.`, 'success')
    
    const source = activeCodeContainer.value?.source
    showUnlockModal.value = false
    unlockModalContainer.value = null
    clearContainerCodeState()
    
    if (source === 'scene') {
      const container = (items.value || []).find((entry: any) => String(entry.id || '').trim().toLowerCase() === containerId.toLowerCase())
      if (container) openContainerFromEntity(container)
    } else {
      const container = (inventoryItems.value || []).find((entry: any) => String(entry.id || '').trim().toLowerCase() === containerId.toLowerCase())
      if (container) openContainerFromInventoryItem(container)
    }
  } catch (error: any) {
    unlockModalError.value = error?.message || "Failed to unlock container with item."
  } finally {
    unlockModalBusy.value = false
  }
}

const handleUnlockDirectSubmit = async () => {
  if (!unlockModalContainer.value || unlockModalBusy.value) return
  const containerId = String(unlockModalContainer.value.id || '').trim()
  if (!containerId) return

  unlockModalBusy.value = true
  unlockModalError.value = ''
  try {
    await api.unlockContainer(props.id, containerId)
    markContainerUnlockedLocally(containerId)
    addNotification(`${unlockModalContainer.value.name || 'Container'} unlocked.`, 'success')

    const source = activeCodeContainer.value?.source
    showUnlockModal.value = false
    unlockModalContainer.value = null
    clearContainerCodeState()

    if (source === 'scene') {
      const container = (items.value || []).find((entry: any) => String(entry.id || '').trim().toLowerCase() === containerId.toLowerCase())
      if (container) openContainerFromEntity(container)
    } else {
      const container = (inventoryItems.value || []).find((entry: any) => String(entry.id || '').trim().toLowerCase() === containerId.toLowerCase())
      if (container) openContainerFromInventoryItem(container)
    }
  } catch (error: any) {
    unlockModalError.value = error?.message || "Guard condition not met. The container remains locked."
  } finally {
    unlockModalBusy.value = false
  }
}

// ---------------------------------------------------------------------------
// Exit interactions
// ---------------------------------------------------------------------------

const handleExitClick = async (exit: any) => {
  if (!exit || isActionInputBlocked.value) return
  if (exitTraversalBusy.value || exitUnlockBusy.value) return

  // Map edges have no 'id' but always have 'from'/'to'. Build a composite key.
  // If a direct exit DB-ID is available (e.g., from unlock modal), use it.
  const exitId = String(exit.id || '').trim()
  const fromId = String(exit.from || '').trim().toUpperCase()
  const toId = String(exit.to || '').trim().toUpperCase()
  const exitRef = exitId || (fromId && toId ? `${fromId}::${toId}` : '')
  if (!exitRef) return

  if (isExitLocked(exit)) {
    closeInlinePrompts()
    exitUnlockModalTarget.value = { ...exit, id: exitRef, name: exitDisplayName(exit) }
    exitUnlockError.value = ''
    showExitUnlockModal.value = true
    return
  }

  if (exit.closed) {
    // The server decides (a scene snapshot may be a clock tick old); no travel overlay, because
    // the usual answer is only the text that says why it is closed.
    await sendMessage(`/traverse_exit ${exitRef}`)
    return
  }

  await traverseSceneExit(exit, exitRef)
}

const isSceneTransitioning = computed(() => {
  return Boolean(exitTraversalBusy.value) || socketIsSceneTransitioning.value || isArriving.value
})

const formatSceneIdToTitle = (rawId?: string | null): string => {
  if (!rawId) return ''
  const trimmed = String(rawId).trim()
  if (trimmed.includes('_') || trimmed.includes('-') || /^[A-Z0-9\s_-]+$/.test(trimmed)) {
    return trimmed
      .replace(/[_-]+/g, ' ')
      .toLowerCase()
      .replace(/\b\w/g, c => c.toUpperCase())
  }
  return trimmed
}

const findMapNode = (sceneId?: string | null): any | null => {
  if (!sceneId) return null
  const raw = String(sceneId).trim()
  if (!raw) return null
  const upper = raw.toUpperCase()
  const safe = raw.replace(/[^a-zA-Z0-9_]/g, '_').toUpperCase()
  const rawNodes = mapData.value?.nodes
  if (!rawNodes) return null
  if (Array.isArray(rawNodes)) {
    return (
      rawNodes.find((n: any) => {
        const nid = String(n?.id || n?.key || '').trim().toUpperCase()
        return nid === upper || nid === safe
      }) || null
    )
  }
  if (typeof rawNodes === 'object') {
    const dict = rawNodes as Record<string, any>
    return dict[safe] || dict[upper] || dict[raw] || null
  }
  return null
}

const isDynamicSceneId = (sceneId?: string | null): boolean => {
  const raw = String(sceneId || '').trim()
  if (!raw) return false
  if (/^DYN_/i.test(raw)) return true
  const safe = raw.replace(/[^a-zA-Z0-9_]/g, '_').toUpperCase()
  const metaNode = nodes.value?.[safe] || nodes.value?.[raw.toUpperCase()] || nodes.value?.[raw]
  if (metaNode?.is_dynamic) return true
  return Boolean(findMapNode(raw)?.is_dynamic)
}

const resolveSceneName = (sceneId?: string | null): string => {
  if (!sceneId) return ''
  const raw = String(sceneId).trim()
  if (!raw) return ''
  const upper = raw.toUpperCase()
  const safe = raw.replace(/[^a-zA-Z0-9_]/g, '_').toUpperCase()

  // 1. Check in nodes dictionary (AdventureLogic.get_all_scene_metadata)
  const node = nodes.value?.[safe] || nodes.value?.[upper] || nodes.value?.[raw]
  const nodeLabel = String(node?.label || node?.name || '').trim()
  if (nodeLabel && nodeLabel !== '?' && !node?.is_unknown) return nodeLabel

  // 2. Check in mapData.nodes (supports both dict and array forms)
  const found = findMapNode(raw)
  const foundLabel = found && !found.is_unknown ? String(found.label || '').trim() : ''
  if (foundLabel && foundLabel !== '?') return foundLabel

  // Never display raw/generated DYN_* IDs in travel UI before materialization
  if (isDynamicSceneId(raw)) return ''

  // 3. Fallback: Format static scene ID to Title Case
  return formatSceneIdToTitle(raw)
}

const resolveSceneImage = (sceneId?: string | null): string | null => {
  if (!sceneId) return null
  const raw = String(sceneId).trim()
  if (!raw) return null
  const upper = raw.toUpperCase()
  const safe = raw.replace(/[^a-zA-Z0-9_]/g, '_').toUpperCase()

  const node = nodes.value?.[safe] || nodes.value?.[upper] || nodes.value?.[raw]
  if (node?.image_url) return String(node.image_url)

  const found = findMapNode(raw)
  return found?.image_url ? String(found.image_url) : null
}

const currentSceneName = computed(() => {
  const curId = sheet.value?.scene_id || sheet.value?.current_scene_id || sheet.value?.current_scene
  if (!curId) return 'Unknown Location'
  return resolveSceneName(curId) || 'New Location'
})

watch(
  nodes,
  () => {
    const active = sceneTransitionTarget.value
    if (!active?.targetSceneId) return
    const resolvedName = resolveSceneName(active.targetSceneId)
    const resolvedImage = resolveSceneImage(active.targetSceneId)
    if (resolvedName && resolvedName !== active.targetSceneName) {
      sceneTransitionTarget.value = {
        ...active,
        targetSceneName: resolvedName,
        targetSceneImage: resolvedImage ?? active.targetSceneImage,
      }
    } else if (resolvedImage && resolvedImage !== active.targetSceneImage) {
      sceneTransitionTarget.value = {
        ...active,
        targetSceneImage: resolvedImage,
      }
    }
  },
  { deep: true },
)

const resolveRegionTransition = (targetSceneId?: string | null): { isRegionChange: boolean; targetRegionName: string | null } => {
  if (!targetSceneId) return { isRegionChange: false, targetRegionName: null }
  const currentSectionId = mapData.value?.current_section_id || null
  const targetSectionId = findMapNode(targetSceneId)?.section_id || null
  if (!currentSectionId || !targetSectionId || currentSectionId === targetSectionId) {
    return { isRegionChange: false, targetRegionName: null }
  }
  const targetRegionName = mapData.value?.sections?.find((s: { id: string; label?: string }) => s.id === targetSectionId)?.label || null
  return { isRegionChange: true, targetRegionName }
}

const traverseSceneExit = async (exit: any, exitRef: string) => {
  exitTraversalBusy.value = exitRef
  const targetId = String(exit?.target_scene_id || (exit?.direction === 'backward' ? exit?.from : exit?.to) || '').trim()
  const knownName = resolveSceneName(targetId)
  const safeTargetName =
    (exit?.target_known && exit?.target_scene_name && !/^DYN_/i.test(String(exit.target_scene_name).trim())
      ? exit.target_scene_name
      : '') || knownName
  const targetSceneName = safeTargetName || 'New Location'
  const regionInfo = resolveRegionTransition(targetId)
  const travelMinutes = Number(exit?.travel_minutes) > 0 ? Number(exit.travel_minutes) : null
  const travelLabel = typeof exit?.travel_label === 'string' && exit.travel_label.trim() ? exit.travel_label.trim() : null
  sceneTransitionTarget.value = {
    label: exitDisplayName(exit),
    targetSceneName,
    targetSceneId: targetId,
    targetSceneImage: exit?.target_scene_image || resolveSceneImage(targetId),
    travelMinutes,
    travelLabel,
    ...regionInfo,
  }
  try {
    // Use the sendMessage pipeline so the scene transition triggers
    // a full LLM narration turn and clears old chat bubbles via the
    // scene_transition SSE event handled in useGameSocket.
    await sendMessage(`/traverse_exit ${exitRef}`)
  } catch (error: any) {
    addNotification(error?.message || 'Failed to traverse the exit.', 'error')
  } finally {
    exitTraversalBusy.value = ''
    sceneTransitionTarget.value = null
  }
}

/**
 * Runs one exit unlock attempt. On success the panel closes and the story is reloaded, so the
 * system message the backend wrote for the unlock shows up in the feed.
 */
const runExitUnlock = async (attempt: (exitId: string) => Promise<unknown>, fallbackError: string) => {
  if (!exitUnlockModalTarget.value || exitUnlockBusy.value) return
  const exitId = String(exitUnlockModalTarget.value.id || '').trim()
  if (!exitId) return

  exitUnlockBusy.value = true
  exitUnlockError.value = ''
  try {
    await attempt(exitId)
  } catch (error: any) {
    exitUnlockError.value = error?.message || fallbackError
    exitUnlockBusy.value = false
    return
  }
  markExitUnlockedLocally(exitId)
  showExitUnlockModal.value = false
  exitUnlockModalTarget.value = null
  try {
    await refreshSession(true)
  } finally {
    exitUnlockBusy.value = false
  }
}

const handleExitUnlockCodeSubmit = (code: string) =>
  runExitUnlock(exitId => api.unlockExitWithCode(props.id, exitId, code), "That code didn't open the way.")

const handleExitUnlockItemSubmit = (itemId: string) =>
  runExitUnlock(exitId => api.unlockExitWithItem(props.id, exitId, itemId), 'Failed to unlock the exit with this item.')

const handleExitUnlockDirectSubmit = () =>
  runExitUnlock(exitId => api.unlockExit(props.id, exitId), 'Guard condition not met. The exit remains locked.')

const markExitUnlockedLocally = (exitId: string) => {
  const normalized = String(exitId || '').trim()
  if (!normalized || !mapData.value) return
  const edges = Array.isArray(mapData.value.edges) ? mapData.value.edges : []
  for (const edge of edges) {
    if (!edge || String(edge.id || '').trim() !== normalized) continue
    edge.is_locked = false
    edge.code_to_unlock = ''
    edge.item_to_unlock = ''
    edge.rule_to_unlock = ''
    edge.unlock_expression = ''
  }
}

const openContainerByHint = (hint: string): boolean => {
  const normalized = String(hint || '').trim().toLowerCase()
  if (!normalized) return false

  const sceneContainer = (items.value || []).find((entry: any) => {
    if (!isContainerEntity(entry)) return false
    const byId = String(entry.id || '').toLowerCase() === normalized
    const byName = String(entry.name || '').toLowerCase() === normalized
    return byId || byName
  })

  if (sceneContainer) {
    return openContainerFromEntity(sceneContainer)
  }

  const inventoryContainer = (inventoryItems.value || []).find((entry: any) => {
    if (!isContainerEntity(entry)) return false
    const byId = String(entry.id || '').toLowerCase() === normalized
    const byName = String(entry.name || '').toLowerCase() === normalized
    return byId || byName
  })

  if (inventoryContainer) {
    return openContainerFromInventoryItem(inventoryContainer)
  }

  return false
}

const openTextLogByHint = async (hint: string): Promise<boolean> => {
  const normalized = String(hint || '').trim().toLowerCase()
  if (!normalized) return false

  const sceneReadable = (items.value || []).find((entry: any) => {
    if (!isReadableEntity(entry)) return false
    const byId = String(entry.id || '').toLowerCase() === normalized
    const byName = String(entry.name || '').toLowerCase() === normalized
    return byId || byName
  })

  if (sceneReadable) {
    await openTextLogFromEntity(sceneReadable)
    return true
  }

  const inventoryReadable = (inventoryItems.value || []).find((entry: any) => {
    if (!isReadableEntity(entry)) return false
    const byId = String(entry.id || '').toLowerCase() === normalized
    const byName = String(entry.name || '').toLowerCase() === normalized
    return byId || byName
  })

  if (inventoryReadable) {
    await openTextLogFromEntity(inventoryReadable)
    return true
  }

  return false
}

const handleSwitchFlipByHint = (hint: string): boolean => {
  const normalized = String(hint || '').trim().toLowerCase()
  if (!normalized) return false

  const matches = (entry: any) => {
    if (!hasSwitchConfig(entry)) return false
    return [entry.id, entry.name].some(value => String(value || '').toLowerCase() === normalized)
  }
  // Portable and equipped items with switch states can be flipped from the inventory or equipment slots.
  const equippedItems = Object.values(sheet.value?.equipment || {}).filter(Boolean)
  const targetSwitch = [
    ...(items.value || []),
    ...(entities.value || []),
    ...(inventoryItems.value || []),
    ...equippedItems,
  ].find(matches)
  if (!targetSwitch) return false

  closeSheetForInlinePrompt()
  openSwitchStateModal(targetSwitch)
  return true
}

const closeContainerModal = () => {
  showContainerModal.value = false
  activeContainer.value = null
}

const containerCodeErrorMessage = ref('')

const clearContainerCodeState = () => {
  awaitingContainerCodeInput.value = false
  containerCodeErrorMessage.value = ''
  activeCodeContainer.value = null
}

const submitContainerCode = async (code: string) => {
  if (!activeCodeContainer.value || containerCodeBusy.value) return
  const containerId = String(activeCodeContainer.value.id || '').trim()
  if (!containerId) return

  containerCodeBusy.value = true
  containerCodeErrorMessage.value = ''
  try {
    await api.unlockContainerWithCode(props.id, containerId, code)
    markContainerUnlockedLocally(containerId)
    addNotification(`${activeCodeContainer.value.name} unlocked.`, 'success')
    const source = activeCodeContainer.value.source
    clearContainerCodeState()

    if (source === 'scene') {
      const container = (items.value || []).find((entry: any) => String(entry.id || '').trim().toLowerCase() === containerId.toLowerCase())
      if (container) openContainerFromEntity(container)
    } else {
      const container = (inventoryItems.value || []).find((entry: any) => String(entry.id || '').trim().toLowerCase() === containerId.toLowerCase())
      if (container) openContainerFromInventoryItem(container)
    }
  } catch (error: any) {
    containerCodeErrorMessage.value = error?.message || "The lock gives a mocking click. That code won't open this container."
  } finally {
    containerCodeBusy.value = false
  }
}

const handlePlayerInput = async (content: string) => {
  const trimmed = String(content || '').trim()
  // `/listen on|off` switches listening mode; any other action ends it first.
  const listenSwitch = trimmed.toLowerCase().match(/^\/listen\s+(on|off)$/)
  if (listenSwitch) {
    if (listenSwitch[1] === 'on') listening.start()
    else await listening.stop()
    return
  }
  await listening.stop()

  if (awaitingContainerCodeInput.value && activeCodeContainer.value) {
    if (!trimmed) return

    if (trimmed.toLowerCase() === '/cancel') {
      const containerName = activeCodeContainer.value.name
      clearContainerCodeState()
      const msg = `Code input cancelled for ${containerName}.`
      addNotification(msg, 'info')
      emitSystemMessage(msg)
      return
    }

    let codeCandidate = ''
    if (trimmed.toLowerCase().startsWith('/code ')) {
      codeCandidate = trimmed.slice(6).trim()
    } else if (!trimmed.startsWith('/')) {
      codeCandidate = trimmed
    }

    if (!codeCandidate) {
      // Keep gameplay controls responsive while the unlock prompt is pending.
      await handlePlayerInputBase(content)
      return
    }

    await submitContainerCode(codeCandidate)
    return
  }

  await handlePlayerInputBase(content)
}

const runContainerAction = async (
  commandBuilder: (containerIdOrName: string) => string,
  keepOpen = false
) => {
  if (!activeContainer.value || containerBusy.value) return
  const identifier = activeContainer.value.id || activeContainer.value.name
  if (!identifier) return

  hoveredEntity.value = null
  containerBusy.value = true
  if (keepOpen) {
    keepPromptOnTurn.value = 'container'
  }
  try {
    await sendMessage(commandBuilder(identifier))
    hoveredEntity.value = null
    if (!keepOpen) {
      closeContainerModal()
    }
  } finally {
    containerBusy.value = false
    hoveredEntity.value = null
  }
}

const handleContainerTakeAll = async () => {
  const keepOpen = hasSwitchConfig(activeContainerEntity.value)
  await runContainerAction((id) => `/container_take_all ${id}`, keepOpen)
}

const handleContainerTakeItem = async (item: any) => {
  const itemRef = String(item?.id || item?.name || '').trim()
  if (!itemRef) return
  const keepOpen = hasSwitchConfig(activeContainerEntity.value) || (activeContainer.value?.items || []).length > 1
  await runContainerAction((id) => `/container_take_item ${id} | ${itemRef}`, keepOpen)
}

const handleContainerDropToScene = async () => {
  const keepOpen = hasSwitchConfig(activeContainerEntity.value)
  await runContainerAction((id) => `/container_drop_scene ${id}`, keepOpen)
}

const handleContainerPutItems = async (itemIds: string[]) => {
  if (!itemIds.length) return
  await runContainerAction((id) => `/container_put_items ${id} | ${itemIds.join(', ')}`, true)
}

// Split entities into NPCs and Objects, and inject the player as the top-listed NPC
const npcs = computed(() => {
  const worldNpcs = entities.value.filter(e => e.entity_type === 'NPC')
  if (sheet.value && sheet.value.name) {
    const playerEntity = {
      id: 'PLAYER',
      entity_type: 'NPC',
      name: sheet.value.name ? `You (${sheet.value.name})` : 'You',
      description: sheet.value.description || 'Your character in this adventure.',
      teaser: sheet.value.teaser || '',
      image_url: sheet.value.profile_image || null,
      role: sheet.value.role || null,
      hp: typeof sheet.value.hp === 'number' ? sheet.value.hp : 100,
      max_hp: typeof sheet.value.max_hp === 'number' ? sheet.value.max_hp : 100,
      mana: typeof sheet.value.mana === 'number' ? sheet.value.mana : 50,
      max_mana: typeof sheet.value.max_mana === 'number' ? sheet.value.max_mana : 50,
      stamina: typeof sheet.value.stamina === 'number' ? sheet.value.stamina : 50,
      max_stamina: typeof sheet.value.max_stamina === 'number' ? sheet.value.max_stamina : 50,
      inventory: Array.isArray(sheet.value.inventory) ? sheet.value.inventory : [],
      status_effects: Array.isArray(sheet.value.status_effects) ? sheet.value.status_effects : []
    }
    return [playerEntity, ...worldNpcs]
  }
  return worldNpcs
})

const isListedInDiscoveries = (entity: any): boolean => {
  if (!entity || entity.entity_type !== 'OBJECT') return false
  if (entity.is_in_inventory) return false

  const metadata = (entity.metadata_json && typeof entity.metadata_json === 'object') ? entity.metadata_json : {}
  const discoveryVisibility = (metadata.discovery_visibility && typeof metadata.discovery_visibility === 'object')
    ? metadata.discovery_visibility
    : {}

  if (typeof discoveryVisibility.listed_in_discoveries === 'boolean') {
    return discoveryVisibility.listed_in_discoveries
  }

  return String(entity.item_type || '').toUpperCase() !== 'SWITCH' && entity.listed_in_discoveries !== false
}

const items = computed(() => entities.value.filter((e: any) => isListedInDiscoveries(e)))
const sceneSwitches = computed(() => entities.value.filter((e: any) => isSwitchEntity(e)))
const inventoryItems = computed(() => sheet.value?.inventory ?? [])
const combatConsumables = computed(() => (sheet.value?.inventory ?? []).filter((item: any) => item?.item_type === 'CONSUMABLE'))

// Exits currently accessible from the player's scene (one-way + bidirectional edges)
const sceneExits = computed<any[]>(() => {
  const edges = Array.isArray(mapData.value?.edges) ? mapData.value.edges : []
  const current = String(sheet.value?.scene_id || sheet.value?.current_scene_id || '').trim().toUpperCase()
  if (!current) return []
  const result: any[] = []
  for (const edge of edges) {
    if (!edge || typeof edge !== 'object') continue
    const fromId = String(edge.from || '').trim().toUpperCase()
    const toId = String(edge.to || '').trim().toUpperCase()
    const exitType = String(edge.exit_type || '').toLowerCase()
    if (fromId === current) {
      const targetId = edge.to || toId
      result.push({
        ...edge,
        direction: 'forward',
        target_scene_id: targetId,
        target_scene_name: resolveSceneName(targetId),
        closed: closedNote(edge, current),
        ...exitTargetInfo(mapData.value, targetId, resolveSceneImage),
      })
    } else if (exitType === 'bidirectional' && toId === current) {
      const targetId = edge.from || fromId
      result.push({
        ...edge,
        direction: 'backward',
        target_scene_id: targetId,
        target_scene_name: resolveSceneName(targetId),
        closed: closedNote(edge, current),
        ...exitTargetInfo(mapData.value, targetId, resolveSceneImage),
      })
    }
  }
  return result
})

const isExitLocked = (exit: any): boolean => {
  if (!exit) return false
  return Boolean(exit.is_locked)
}

/** The exit's label, else its target scene (labels are optional; see utils/exitLabel.ts). */
const exitDisplayName = (exit: any): string => {
  if (!exit) return 'Exit'
  return exitNameOf(exit.label, exit.target_scene_name || resolveSceneName(String(exit.target_scene_id || exit.to || '')))
}


// Recover from stale snapshots where edges lack the WorldExit UUID by refreshing once.
watch(sceneExits, (exits) => {
  if (!exits || exits.length === 0) return
  const needsRefresh = exits.some((e: any) => {
    const id = String(e?.id || '').trim()
    return !id
  })
  if (needsRefresh && typeof refreshSession === 'function') {
    void refreshSession()
  }
})
const isCombatActive = computed(() => !!combat.value?.active)
const showCombatDialog = computed(() => {
  if (isClosingCombat.value) return false
  return !!combat.value && (!!combat.value.active || !!combat.value.loot_pending || !!combat.value.outcome)
})
const combatActionInFlight = ref(false)
const isClosingCombat = ref(false)
watch(showCombatDialog, (open) => { combatDialogOpen.value = open }, { immediate: true })
const isCombatEvaluating = computed(() => combatActionInFlight.value)
const showsMechanics = computed(() => {
  const mode = (sheet.value as any)?.rule_enforcement_mode as string | undefined
  return mode === 'rpg' || mode === 'story' || mode === 'strict'
})

/** Context tags for the guide's "Relevant now" section (see help/helpContext.ts). */
const helpContexts = computed((): string[] =>
  activeHelpContexts({
    combat: isCombatActive.value,
    agentActive: Boolean(sheet.value?.agent_active),
    dialogue: isDialogOpen.value,
    mechanics: showsMechanics.value,
  }),
)
/** Topic requested through `/help <topic>`; null opens the guide's default article. */
const helpInitialSlug = ref<string | null>(null)

function openHelp(topic: string | null = null): void {
  helpInitialSlug.value = resolveHelpTopic(topic)?.slug ?? null
  gameHub.activeTab.value = 'guide'
}

watch(combat, (newCombat) => {
  if (!newCombat) {
    isClosingCombat.value = false
  }
})

useGameUiFeedback({
  sheet,
  nodes,
  quests,
  inventoryGlow,
  mapGlow,
  questGlow,
})

const handleTakeDirect = async (entity: any) => {
  if (isActionInputBlocked.value) return
  hoveredEntity.value = null
  await sendMessage(`/take_direct ${entity.id || entity.name}`)
}

const isItemInInventory = (entityOrId: any): boolean => {
  if (!entityOrId) return false
  if (typeof entityOrId === 'object') {
    if (entityOrId.is_in_inventory === true || entityOrId.current_scene_id === 'INVENTORY') {
      return true
    }
  }
  const rawId = typeof entityOrId === 'string' ? entityOrId : entityOrId.id
  const normId = String(rawId || '').trim().toLowerCase()
  if (!normId) return false
  return (inventoryItems.value || []).some((item: any) => {
    const itemId = String(typeof item === 'string' ? item : item?.id || '').trim().toLowerCase()
    return itemId === normId
  })
}

const canTakeTextLog = computed(() => {
  const entity = activeTextLog.value?.rawEntity
  if (!entity) return false
  if (entity.is_portable === false) return false
  return !isItemInInventory(entity)
})

const handleTextLogTake = async () => {
  if (!activeTextLog.value?.rawEntity || isTakingTextLog.value) return
  isTakingTextLog.value = true
  try {
    await handleTakeDirect(activeTextLog.value.rawEntity)
  } finally {
    isTakingTextLog.value = false
    // Taking the readable ends reading it; it can be reopened from the inventory.
    closeTextLogModal()
  }
}
const currentSceneDescription = computed(() => nodes.value[sheet.value?.scene_id || '']?.description || 'The current location of your adventure.')

// Buzz, the fairy who sells hints for the current chapter.
const buzz = useBuzzHint({
  gameId: () => props.id,
  language,
  blockedReason: () => {
    if (isCombatActive.value) return 'Buzz keeps well away from fights.'
    if (isPassRunning.value) return 'The Game Master is still resolving your previous move.'
    return null
  },
  speaks: () => audioService.autoSpeechEnabled.value && audioService.isUnlocked.value && autoSpeakSettings.value.npcs,
  speechContext: () => ({
    adventureId: sheet.value?.adventure_id || undefined,
    sessionId: props.id,
    title: sheet.value?.adventure_title || undefined,
  }),
  beforeOpen: () => {
    gameHub.close()
    hoveredEntity.value = null
  },
  onBought: () => refreshSession(true),
  notify: addNotification,
})

const {
  showDebug,
  fullWorldDebug,
  goBack,
  openDebugInspector,
  runDebugCommand,
  handlePlayerInput: handlePlayerInputBase,
} = useGameCommandFlow({
  routeId: computed(() => props.id),
  sheet,
  isActionInputBlocked,
  isCombatActive,
  disconnect,
  router,
  sendMessage,
  showMap,
  showSheet,
  showQuests,
  openHint: () => void buzz.open(),
  openHelp,
  openRest: openRestPanel,
  addNotification,
  emitSystemMessage,
})

const { speakDialogChoice } = useGameAutoSpeak({
  messages,
  dialogLine,
  status,
  inputLocked,
  isCombatActive,
  currentSceneDescription,
  sheet,
  npcMetadata,
  sessionId: computed(() => props.id),
  autoSpeakSettings,
  // A choice dialog no longer silences speech: it usually opens at the end of the turn whose
  // narration is still being read, and cutting that off mid-sentence felt broken.
  // The new scene's narration waits until the travel overlay is gone.
  speechDeferred: computed(() => isSceneTransitioning.value || cutscenePlayer.isActive.value || restCurtain.isActive.value),
  // tw.audio.stop_speech(): no auto-speech until the player's next action.
  speechHeld: gameAudio.speechHeld,
  playerTravel: computed(() => Boolean(exitTraversalBusy.value)),
})

watch(
  dynamicInterlude,
  (interlude) => {
    if (!interlude?.quote) return
    if (!audioService.autoSpeechEnabled.value || !audioService.isUnlocked.value) return
    if (!autoSpeakSettings.value.npcs || gameAudio.speechHeld.value) return
    const rawTone = sheet.value?.adventure_tone
    const toneText = typeof rawTone === 'string' ? rawTone : rawTone?.id || rawTone?.name || undefined
    const speakerName = interlude.speaker_name || interlude.speaker || undefined
    void audioService.enqueueSpeak(interlude.quote, {
      adventureId: sheet.value?.adventure_id || undefined,
      sessionId: props.id,
      title: sheet.value?.adventure_title || undefined,
      sceneName: sheet.value?.current_scene || undefined,
      tone: toneText,
      npcMetadata: npcMetadata.value,
      voiceOverride: interlude.voice || speakerName,
      speaker: speakerName,
    })
  },
  { flush: 'post' },
)

/** Opens a page of the game hub with what it loads first (checkpoints). */
function openHubPage(tab: HubTabId, sheetTab?: SheetTabId): void {
  if (tab === 'log') {
    void openChroniclesModal()
    return
  }
  if (tab === 'guide') {
    helpInitialSlug.value = null
  }
  if (tab === 'hero') {
    sheetInitialTab.value = null
    if (sheetTab) void nextTick(() => { sheetInitialTab.value = sheetTab })
  }
  gameHub.activeTab.value = tab
}

// Leaving the hero page (closing the hub or switching pages) ends the companion view.
watch(showSheet, (open, wasOpen) => {
  if (open || !wasOpen) return
  sheetInitialSubject.value = 'hero'
  if (sheetDirty.value) handleSheetChanged()
})

const hubBadges = computed((): Partial<Record<HubTabId, number>> => ({
  hero: inventoryItems.value.length,
  memories: worldMemories.value.length,
}))

/** Another layer than the play view owns the keyboard. */
const shortcutsBlocked = computed(
  () =>
    buzz.phase.value !== 'hidden' ||
    isCombatActive.value ||
    cutscenePlayer.isActive.value ||
    restCurtain.isActive.value ||
    showSettingsModal.value ||
    showExitModal.value ||
    showDebug.value ||
    showNoteModal.value ||
    showRestoreConfirmModal.value,
)

useHubShortcuts({
  activeTab: gameHub.activeTab,
  open: openHubPage,
  close: gameHub.close,
  openHint: () => void buzz.open(),
  blocked: () => shortcutsBlocked.value,
})

const handleTrackQuest = (questId: string | null) => {
  setTrackedQuest(questId)
  showQuests.value = false
}

useGameSessionLifecycle({
  routeId: computed(() => props.id),
  status,
  gameSettings,
  router,
  connect,
  disconnect,
  closePanels: () => {
    showSheet.value = false
    showMap.value = false
    showQuests.value = false
    buzz.close()
    showDebug.value = false
  },
})

const {
  hoveredEntity,
  tooltipImageFailed,
  contextMenu,
  tooltipStyle,
  isConsumableHover,
  handleHover,
  handleChatNpcHover,
  onTooltipImageError,
  openContextMenu,
  openInventoryContextMenu,
  handleMenuSelect,
} = useGameInteractionState({
  isActionInputBlocked,
  ruleMode: computed(() => sheet.value?.rule_enforcement_mode),
  npcMetadata,
  npcEntities: npcs,
  playerSheet: sheet,
  handlePlayerInput,
  onAction: () => {
    if (showSheet.value) sheetDirty.value = true
  },
  onDirectAction: (action: string) => {
    if (action.startsWith(PREFILL_SAY_TO_PREFIX)) {
      const npcName = action.replace(PREFILL_SAY_TO_PREFIX, '').trim()
      const prefill = npcName ? `/say to ${npcName}: ` : '/say to '
      dialogPanel.value?.setInputText(prefill)
      return true
    }

    if (action.startsWith(FLIP_SWITCH_PREFIX)) {
      const hint = action.replace(FLIP_SWITCH_PREFIX, '').trim()
      return handleSwitchFlipByHint(hint)
    }

    if (action.startsWith(TIME_SKIP_PREFIX)) {
      return openTimeSkip(action.replace(TIME_SKIP_PREFIX, '').trim())
    }

    if (action.startsWith(COMBINE_WITH_PREFIX)) {
      return openCombinePanel(action.replace(COMBINE_WITH_PREFIX, '').trim())
    }

    if (action.startsWith(OPEN_COMPANION_SHEET_PREFIX)) {
      sheetInitialSubject.value = 'companion'
      sheetInitialTab.value = 'hero'
      showSheet.value = true
      return true
    }

    if (action.startsWith(RECRUIT_PREFIX)) {
      return openRecruitPanel(action.replace(RECRUIT_PREFIX, '').trim())
    }
    if (action.startsWith(GIVE_TO_PREFIX)) {
      return openGivePanel(action.replace(GIVE_TO_PREFIX, '').trim())
    }
    if (action.startsWith(QUANTITY_PREFIX)) {
      quantityRequest.value = JSON.parse(action.slice(QUANTITY_PREFIX.length))
      return true
    }

    if (!action.startsWith(CONTAINER_OPEN_PREFIX)) {
      if (!action.startsWith(TEXT_LOG_OPEN_PREFIX)) {
        return false
      }
      const hint = action.replace(TEXT_LOG_OPEN_PREFIX, '').trim()
      void openTextLogByHint(hint)
      return true
    }

    const hint = action.replace(CONTAINER_OPEN_PREFIX, '').trim()
    return openContainerByHint(hint)
  },
})



const handleEquipFromSheet = async (name: string, slot?: string) => {
  applyOptimisticEquip(sheet.value, name, slot)
  sheetDirty.value = true
  const cmd = slot ? `/equip ${name} | ${slot}` : `/equip ${name}`
  await gameActionService.sendIfUnlocked(isActionInputBlocked.value, sendMessage, cmd)
}

const handleUnequipFromSheet = async (slot: string) => {
  applyOptimisticUnequip(sheet.value, slot)
  sheetDirty.value = true
  await gameActionService.sendIfUnlocked(isActionInputBlocked.value, sendMessage, `/unequip ${slot}`)
}

const handleConsumeFromSheet = async (name: string) => {
  sheetDirty.value = true
  await gameActionService.sendIfUnlocked(isActionInputBlocked.value, sendMessage, `/consume ${name}`)
}

/** Orders and handovers from the companion page of the hero dialog. */
const handleSheetCommand = async (cmd: string) => {
  sheetDirty.value = true
  await gameActionService.sendIfUnlocked(isActionInputBlocked.value, sendMessage, cmd)
}

const handleSheetChanged = async () => {
  // Closing/viewing the sheet must never trigger an autonomous GM turn.
  // Player-initiated actions already send explicit commands.
  sheetDirty.value = false
}

const handleCombatAttack = async (targetId: string | null = null, weaponId: string | null = null) => {
  // `--with` picks one of several equipped weapons (see combat/player_actions.py).
  const command = ['/attack', targetId, weaponId ? `--with ${weaponId}` : null].filter(Boolean).join(' ')
  const dispatched = await gameActionService.runCombatCommand(combatActionInFlight, sendMessage, command)
  if (!dispatched) {
    const blockedMsg = 'Your move is still being resolved. Hold your stance for a moment.'
    addNotification(blockedMsg, 'info')
    emitSystemMessage(blockedMsg)
  }
}

const handleCombatRun = async () => {
  const dispatched = await gameActionService.runCombatCommand(combatActionInFlight, sendMessage, '/run')
  if (!dispatched) {
    const blockedMsg = 'Your move is still being resolved. Hold your stance for a moment.'
    addNotification(blockedMsg, 'info')
    emitSystemMessage(blockedMsg)
  }
}

const handleCombatConsume = async (name: string) => {
  const dispatched = await gameActionService.runCombatCommand(combatActionInFlight, sendMessage, `/consume ${name}`)
  if (!dispatched) {
    const blockedMsg = 'Your move is still being resolved. Hold your stance for a moment.'
    addNotification(blockedMsg, 'info')
    emitSystemMessage(blockedMsg)
  }
}

const handleCombatRest = async () => {
  const dispatched = await gameActionService.runCombatCommand(combatActionInFlight, sendMessage, '/rest')
  if (!dispatched) {
    const blockedMsg = 'Your move is still being resolved. Hold your stance for a moment.'
    addNotification(blockedMsg, 'info')
    emitSystemMessage(blockedMsg)
  }
}

const handleCombatSpecial = async (actionId: string, targetId: string | null = null) => {
  const command = targetId ? `/special ${actionId} ${targetId}` : `/special ${actionId}`
  const dispatched = await gameActionService.runCombatCommand(combatActionInFlight, sendMessage, command)
  if (!dispatched) {
    const blockedMsg = 'Your move is still being resolved. Hold your stance for a moment.'
    addNotification(blockedMsg, 'info')
    emitSystemMessage(blockedMsg)
  }
}

/** Mark: the companion attacks only this target (free action); null lifts the mark. */
const handleCombatMark = async (targetId: string | null) => {
  const command = targetId ? `mark ${targetId}` : 'mark'
  await gameActionService.runCombatCommand(combatActionInFlight, sendMessage, command)
}

const handleCombatDebugWin = async () => {
  await sendMessage('/debug win_fight')
}

const handleCombatDebugLoose = async () => {
  await sendMessage('/debug loose_fight')
}

const handleLootTake = async (item: any) => {
  await gameActionService.runLootCommand(combatActionInFlight, sendMessage, 'take', item)
}

const handleLootLeave = async (item: any) => {
  await gameActionService.runLootCommand(combatActionInFlight, sendMessage, 'leave', item)
}

const handleLootDone = async (action: 'done' | 'take_all' = 'done') => {
  await gameActionService.runLootDone(
    combatActionInFlight,
    sendMessage,
    () => {
      isClosingCombat.value = true
    },
    () => {
      // Reset the guard once the fight is gone, and also when the loot phase is still open
      // (the /loot request failed or was cut off): otherwise the dialog stays hidden while the
      // server keeps rejecting every message with "Loot phase active".
      if (!combat.value || combat.value.loot_pending || combat.value.active) {
        isClosingCombat.value = false
      }
    },
    action,
  )
}

/**
 * The protagonist fell: the adventure is over. Closing the dialog releases the ending (epilogue
 * and ending card in the story feed); the server clears the fight when it writes the ending.
 * A debug "Lose fight" does not end the adventure, so that fight is closed the normal way.
 */
const handleCombatDefeatDismissed = async () => {
  if (status.value !== 'game_over') {
    await handleLootDone('done')
    return
  }
  isClosingCombat.value = true
}

watch(showCombatDialog, (visible) => {
  if (!visible) {
    combatActionInFlight.value = false
  }
})

// Autonomous Play-Agent loop (auto mode)
usePlayAgentAutoLoop()
</script>

<template>
  <main 
    class="h-full min-h-0 bg-slate-950 flex flex-col font-sans overflow-hidden relative"
    :class="{ 'selection-mode': activeActionId }"
  >
    <div class="absolute top-16 inset-x-4 sm:inset-x-6 z-50 pointer-events-auto flex flex-col gap-2.5">
      <div v-if="configState.isLoaded && !configState.hasLlmConfig">
        <SetupWarningBanner />
      </div>

      <div
        v-if="isLegacyFormat && showLegacyFormatWarning"
        class="bg-rose-950/90 border border-rose-500/40 rounded-xl p-3 sm:p-4 text-rose-200 shadow-2xl backdrop-blur-xl flex items-center justify-between gap-3"
      >
        <div class="flex items-center gap-2.5 sm:gap-3 text-xs sm:text-sm">
          <i class="ra ra-warning text-base sm:text-lg text-rose-400 shrink-0"></i>
          <div>
            <strong class="font-bold text-rose-300">Outdated Adventure Format:</strong>
            <span class="text-slate-200 ml-1">This session was created with an outdated adventure format. Unpredictable side effects may occur during gameplay.</span>
          </div>
        </div>
        <button
          class="text-rose-400 hover:text-white text-xs uppercase tracking-wider font-bold px-2 py-1 rounded bg-white/5 hover:bg-white/10 shrink-0"
          @click="showLegacyFormatWarning = false"
        >
          Dismiss
        </button>
      </div>
    </div>

    <ImmersiveGameView
      :shortcuts-blocked="shortcutsBlocked"
      ref="dialogPanel"
      :messages="feedMessages"
      :has-older-messages="hasOlderMessages"
      :load-older-messages="loadOlderMessages"
      :scene-nodes="nodes"
      :sequence-titles="sequenceTitles"
      :sequence-details="sequenceDetails"
      :awards="awards"
      :status="status"
      :npc-metadata="npcMetadata"
      :entities="entities"
      :inventory="inventoryItems"
      :scene-exits="sceneExits"
      :scene-switches="sceneSwitches"
      :items="items"
      :tracked-quest="trackedQuest"
      :status-text="statusText"
      :show-debug-log="showDebugLog"
      :debug-logs="debugLogs"
      :inventory-glow="inventoryGlow"
      :map-glow="mapGlow"
      :quest-glow="questGlow"
      :active-action-id="activeActionId"
      :mode="sheet?.rule_enforcement_mode"
      :input-locked="isActionInputBlocked"
      :sheet="sheet"
      :game-id="props.id"
      :current-scene-image="currentSceneImage"
      :adventure-image="adventureImage"
      :current-scene-name="currentSceneName"
      :current-scene-description="currentSceneDescription"
      :prompt-suggestions="promptSuggestions"
      :world-memories="worldMemories"
      :exp="sheet?.exp || 0"
      :game-time="gameTime"
      :clock-tick="clockTick"
      :is-checkpoint-saving="isCheckpointSaving"
      :exit-traversal-busy="exitTraversalBusy"
      :is-scene-transitioning="isSceneTransitioning"
      :dynamic-interlude="dynamicInterlude"
      :scene-transition-target="sceneTransitionTarget || arrivalTarget"
      :exit-unlock-busy="exitUnlockBusy"
      :turn-error="turnError"
      :active-sequence="activeSequence"
      :adventure-title="displayAdventureTitle"
      :has-inline-prompt="isChoicePanelOpen || isInlinePromptOpen"
      :listening-active="listening.active.value"
      :listen-available="listenAvailable"
      @send="handlePlayerInput"
      @toggle-listening="toggleListening"
      @retry-turn="retryLastAction"
      @cancel-turn-error="cancelTurnError"
      @open-sheet="(tab?: SheetTabId) => { sheetInitialTab = tab ?? null; showSheet = true }"
      @open-map="showMap = true"
      @open-quests="showQuests = true"
      @open-chronicles="openChroniclesModal"
      @open-memories="showMemoriesModal = true"
      @open-settings="openSettingsModal"
      @open-debug="openDebugInspector"
      @open-hint="buzz.open()"
      @open-rest="handlePlayerInput('/rest')"
      @npc-hover="(ent, event) => typeof ent === 'object' && ent !== null ? handleHover(ent, event) : handleChatNpcHover(ent, event)"
      @npc-leave="hoveredEntity = null"
      @npc-click="(name) => handleEntityClick({ name, entity_type: 'NPC' })"
      @item-hover="(item, event) => handleHover({ ...item, entity_type: 'ITEM', description: item.description || 'A mysterious item in your possession.' }, event)"
      @item-leave="hoveredEntity = null"
      @item-click="handleEntityClick"
      @take-direct="handleTakeDirect"
      @npc-contextmenu="(entity, event) => openContextMenu(entity, event)"
      @item-contextmenu="(entity, event) => openContextMenu(entity, event)"
      @traverse-exit="handleExitClick"
      @switch-flip="openSwitchStateModal"
      @exit-session="showExitModal = true"
      @back-to-menu="goBack"
    >
      <template #header-audio>
        <GameAudioToggle
          v-if="hasAudio"
          :muted="audioMuted"
          :volume="audioVolume"
          :generating="isAudioGenerating"
          :error="audioError"
          :playing="isAudioPlaying"
          @toggle="gameAudio.toggleMuted()"
          @stop="gameAudio.stopCurrent()"
          @volume="gameAudio.setVolume"
        />
      </template>
      <template #story-end>
        <DialogChoicePanel
          :open="isChoicePanelOpen"
          :dialog="pendingDialog"
          :busy="dialogChoiceBusy"
          :error-message="dialogChoiceError"
          :roll="dialogRoll"
          @choose="handleDialogChoice"
          @rolled="finishDialogRoll"
        />
        <LockUnlockPanel
          :open="showUnlockModal"
          :container="unlockModalContainer"
          :inventory-items="inventoryItems"
          :busy="unlockModalBusy"
          :error-message="unlockModalError"
          kind="container"
          @close="showUnlockModal = false"
          @submit-code="handleUnlockCodeSubmit"
          @use-key-item="handleUnlockItemSubmit"
          @unlock-direct="handleUnlockDirectSubmit"
          @item-hover="(item, event) => handleHover(item, event)"
          @item-leave="hoveredEntity = null"
        />
        <LockUnlockPanel
          :open="showExitUnlockModal"
          :container="exitUnlockModalTarget"
          :inventory-items="inventoryItems"
          :busy="exitUnlockBusy"
          :error-message="exitUnlockError"
          kind="exit"
          @close="showExitUnlockModal = false"
          @submit-code="handleExitUnlockCodeSubmit"
          @use-key-item="handleExitUnlockItemSubmit"
          @unlock-direct="handleExitUnlockDirectSubmit"
          @item-hover="(item, event) => handleHover(item, event)"
          @item-leave="hoveredEntity = null"
        />
        <ContainerPanel
          :open="showContainerModal"
          :title="activeContainer?.name || 'Container'"
          :items="activeContainer?.items || []"
          :image-url="activeContainer?.imageUrl || null"
          :busy="containerBusy"
          :container-id="activeContainer?.id || ''"
          :container-entity="activeContainerEntity"
          :inventory-items="inventoryItems"
          :can-put="!!activeContainer?.canPut"
          @close="closeContainerModal"
          @take-all="handleContainerTakeAll"
          @take-item="handleContainerTakeItem"
          @drop-to-scene="handleContainerDropToScene"
          @put-items="handleContainerPutItems"
          @select-switch-state="handleContainerSwitchStateSelect"
          @item-hover="(item, event) => handleHover(item, event)"
          @item-leave="hoveredEntity = null"
        />
        <RecruitPanel
          :open="showRecruitPanel"
          :npc-name="recruitTarget?.name || ''"
          :npc-image-url="recruitTarget?.imageUrl || null"
          :hint="recruitTarget?.hint || ''"
          :inventory-items="inventoryItems"
          :busy="recruitBusy || isActionInputBlocked"
          @close="closeRecruitPanel"
          @offer="submitRecruit"
          @item-hover="(item, event) => handleHover(item, event)"
          @item-leave="hoveredEntity = null"
        />
        <GivePanel
          :open="showGivePanel"
          :npc-name="giveTarget?.name || ''"
          :npc-image-url="giveTarget?.imageUrl || null"
          :inventory-items="inventoryItems"
          :busy="giveBusy || isActionInputBlocked"
          @close="closeGivePanel"
          @give="submitGive"
          @item-hover="(item, event) => handleHover(item, event)"
          @item-leave="hoveredEntity = null"
        />
        <RestPanel
          :open="showRestPanel"
          :game-time="gameTime"
          :day-phases="sheet?.time_config?.day_phases"
          :range="sheet?.rest_range"
          :busy="isActionInputBlocked"
          @close="closeRestPanel"
          @rest="submitRest"
        />
        <TimeSkipPanel
          :open="timeSkipItem !== null"
          :item="timeSkipItem"
          :game-time="gameTime"
          :busy="isActionInputBlocked"
          @close="closeTimeSkip"
          @skip="submitTimeSkip"
        />
        <CombinePanel
          :open="showCombinePanel"
          :seed-item="combineSeedItem"
          :inventory-items="inventoryItems"
          :scene-items="items"
          :busy="isActionInputBlocked"
          @close="showCombinePanel = false"
          @combine="handleCombineSubmit"
          @item-hover="(item, event) => handleHover(item, event)"
          @item-leave="hoveredEntity = null"
        />
        <SwitchStatePanel
          :open="showSwitchStateModal"
          :switch-entity="switchUnlockModalEntity"
          @close="showSwitchStateModal = false"
          @select-state="handleSwitchStateSelect"
        />
        <SwitchUnlockPanel
          :open="showSwitchUnlockModal"
          :switch-entity="switchUnlockModalEntity"
          :target-state="switchUnlockTargetState"
          :inventory-items="inventoryItems"
          :busy="switchUnlockBusy"
          :error-message="switchUnlockError"
          @close="showSwitchUnlockModal = false"
          @submit-code="handleSwitchFlipCodeSubmit"
          @use-key-item="handleSwitchFlipItemSubmit"
        />
        <TextLogPanel
          :open="showTextLogModal"
          :game-id="props.id"
          :title="activeTextLog?.title || 'Text Log'"
          :format="activeTextLog?.format || 'DOCUMENT'"
          :content="activeTextLog?.content || ''"
          :image-url="activeTextLog?.imageUrl || null"
          :can-take="canTakeTextLog"
          :is-taking="isTakingTextLog"
          :auto-speak="autoSpeakSettings.readables"
          @take="handleTextLogTake"
          @close="closeTextLogModal"
        />
      </template>
    </ImmersiveGameView>

    <!-- The action bar's pages: one full-screen dialog (hero, quests, map, log, memories) -->
    <GameHubDialog
      :active-tab="gameHub.activeTab.value"
      :badges="hubBadges"
      @select="(tab: HubTabId) => openHubPage(tab)"
      @close="gameHub.close()"
    >
      <template #hero>
        <CharacterSheetModal
          :open="true"
          embedded
          :sheet="sheet" 
          :is-debug="!!sheet?.debug_mode"
          :initial-tab="sheetInitialTab"
          :initial-subject="sheetInitialSubject"
          @close="showSheet = false"
          @command="handleSheetCommand"
          @equip="handleEquipFromSheet"
          @unequip="handleUnequipFromSheet"
          @consume="handleConsumeFromSheet"
          @open-container="openContainerFromInventoryItem"
          @read-item="openTextLogFromEntity"
          @changed="handleSheetChanged"
          @item-hover="(item, event) => handleHover({ ...item, entity_type: 'ITEM', description: item.description || 'A mysterious item in your possession.' }, event)"
          @item-leave="hoveredEntity = null"
          @item-contextmenu="(item, event) => openInventoryContextMenu(item, event)"
          @inspect-item="handleInspectInventoryItem"
          @flip-switch="handleFlipInventorySwitch"
          @time-skip="openTimeSkip"
        />
      </template>
      <template #quests>
        <QuestsModal
          is-open
          embedded
          :quests="quests" 
          :active-sequence="activeSequence"
          :awards="awards"
          :tracked-quest-id="trackedQuestId" 
          :tracker-hidden="isQuestTrackerHidden"
          @close="showQuests = false" 
          @track-quest="handleTrackQuest"
          @toggle-tracker="(val: boolean) => isQuestTrackerHidden = val"
        />
      </template>
      <template #map>
        <MapModal
          :open="true"
          embedded
          :map-data="mapData"
          :nodes="nodes"
          :is-debug="!!sheet?.debug_mode"
          :game-id="props.id"
          @close="showMap = false"
          @travel="handleFastTravel"
        />
      </template>
      <template #log>
        <ChroniclesModal
          :open="true"
          embedded
          :checkpoints="checkpoints"
          :loading="isLoadingCheckpoints"
          :restoring-id="restoringCheckpointId"
          @close="showChroniclesModal = false"
          @restore="restoreCheckpoint"
        />
      </template>
      <template #guide>
        <HelpCenter embedded :initial-slug="helpInitialSlug" :contexts="helpContexts" />
      </template>
      <template #memories>
        <WorldMemoriesModal
          embedded
          :memories="worldMemories"
          :compressed-history="sheet?.compressed_history"
          @close="showMemoriesModal = false"
        />
      </template>
    </GameHubDialog>
    <BuzzHintOverlay
      :phase="buzz.phase.value"
      :line="buzz.line.value"
      :offer="buzz.offer.value"
      :error="buzz.error.value"
      @choose="buzz.choose"
      @repeat="buzz.repeatLast"
      @stay="buzz.stay"
      @close="buzz.close"
    />
    <CutsceneOverlay
      :cutscene="cutscenePlayer.active.value"
      :auto-speech="audioService.autoSpeechEnabled.value && audioService.isUnlocked.value"
      :skin="cutsceneSkin"
      :skin-style="cutsceneSkinStyle"
      @finished="cutscenePlayer.finish"
    />
    <RestOverlay
      :scene="restCurtain.active.value"
      :skin="cutsceneSkin"
      :skin-style="cutsceneSkinStyle"
      :twelve-hours="/[AP]M/i.test(gameTime?.time || '')"
      :reduced-motion="prefersReducedMotion"
      @finished="restCurtain.finish"
    />

    <SessionNoteModal
      v-if="showNoteModal"
      :initial-note="statusNote || ''"
      :is-saving="isSavingNote"
      @close="showNoteModal = false"
      @save="saveSessionNote"
    />
    <SessionSettingsModal
      v-if="showSettingsModal"
      :initial-turns="sheet?.max_memory_turns ?? 10"
      :initial-narration-style="sheet?.narration_style"
      :initial-compression="sheet?.enable_history_compression ?? true"
      :initial-npc-chatter="sheet?.npc_chatter?.enabled ?? true"
      :npc-chatter-available="!!sheet?.npc_chatter?.available"
      :initial-silent-protagonist="sheet?.silent_protagonist ?? false"
      :initial-auto-speech="audioService.autoSpeechEnabled.value"
      :initial-auto-speak-settings="autoSpeakSettings"
      :initial-language="language"
      :initial-reading-help="readingHelpEnabled"
      :initial-my-language="myLanguage"
      :initial-tab="settingsInitialTab"
      :initial-skin="skinPreference"
      :initial-density="textDensity"
      :initial-text-scale="textScale"
      :initial-scene-sidebar="sceneSidebarEnabled"
      :auto-skin="autoSkin"
      :auto-skin-reason="autoSkinReason"
      :tts-available="configState.isTtsEnabled"
      :is-saving="isSavingSettings"
      @close="showSettingsModal = false"
      @save="saveSessionSettings"
    />
    <CheckpointRestoreConfirmModal
      :open="showRestoreConfirmModal"
      :checkpoint="pendingRestoreCheckpoint"
      :busy="!!restoringCheckpointId"
      @close="closeRestoreConfirmModal"
      @confirm="confirmRestoreCheckpoint"
    />
    <DebugModal 
      :open="showDebug" 
      :data="{ 
        sheet, 
        messages, 
        status, 
        entities, 
        quests, 
        nodes, 
        npcMetadata, 
        currentSceneImage,
        adventureImage,
        fullWorld: fullWorldDebug
      }" 
      :map-data="mapData"
      :nodes="nodes"
      :execute-command="runDebugCommand"
      @close="showDebug = false" 
    />

    <FightDialogModal
      :open="showCombatDialog"
      :combat="combat"
      :consumables="combatConsumables"
      :npc-metadata="npcMetadata"
      :player-sheet="sheet"
      :evaluating="isCombatEvaluating"
      :is-debug="!!sheet?.debug_mode"
      :scene-image="currentSceneImage"
      @attack="handleCombatAttack"
      @run="handleCombatRun"
      @rest="handleCombatRest"
      @special="handleCombatSpecial"
      @mark="handleCombatMark"
      @consume="handleCombatConsume"
      @loot-take="handleLootTake"
      @loot-leave="handleLootLeave"
      @loot-done="handleLootDone('done')"
      @loot-take-all="handleLootDone('take_all')"
      @defeat-dismissed="handleCombatDefeatDismissed"
      @debug-win="handleCombatDebugWin"
      @debug-loose="handleCombatDebugLoose"
      @entity-hover="(entity, event) => handleHover(entity, event)"
      @entity-leave="hoveredEntity = null"
    />

    <AdventureGeneratorModal
      :open="showGeneratorModal"
      :proposal="generatorProposal"
      @close="closeGeneratorModal"
      @completed="(_advId, title) => {
        emitSystemMessage(`SYSTEM: Adventure '${title}' successfully created and added to your archives.`)
        addNotification(`Adventure '${title}' created successfully!`, 'success')
      }"
    />

    <ExitSessionModal
      :open="showExitModal"
      :adventure-title="displayAdventureTitle"
      @close="showExitModal = false"
      @confirm="handleExitSession"
    />

    <!-- HOVER TOOLTIP -->
    <GameHoverTooltip
      :hovered-entity="isDialogOpen ? null : hoveredEntity"
      :tooltip-style="tooltipStyle"
      :tooltip-image-failed="tooltipImageFailed"
      :shows-mechanics="showsMechanics"
      :is-consumable-hover="isConsumableHover"
      :rule-mode="sheet?.rule_enforcement_mode"
      @image-error="onTooltipImageError"
    />

    <!-- CONTEXT MENU -->
    <Teleport to="body">
      <ContextMenu
        v-if="contextMenu"
        :x="contextMenu.x"
        :y="contextMenu.y"
        :items="contextMenu.items"
        :title="contextMenu.title"
        @close="contextMenu = null"
        @select="handleMenuSelect"
      />
    </Teleport>

    <DropQuantityModal
      :open="quantityRequest !== null"
      :item-name="quantityRequest?.name ?? ''"
      :verb="quantityRequest?.verb ?? 'Drop'"
      :max-count="quantityRequest?.count ?? 1"
      @close="quantityRequest = null"
      @confirm="confirmQuantity"
    />

    <!-- RESUMING/LOADING OVERLAY -->
    <Teleport to="body">
      <div
        v-if="status === 'loading'"
        class="fixed inset-0 z-[220] bg-slate-950/75 backdrop-blur-sm flex items-center justify-center px-6"
      >
        <div class="w-full max-w-md rounded-2xl border border-white/15 bg-slate-900/95 p-7 shadow-2xl animate-fade-in">
          <div class="flex items-start gap-4">
            <div class="w-12 h-12 rounded-xl bg-emerald-500/15 border border-emerald-500/25 flex items-center justify-center shrink-0">
              <i class="ra ra-cycle animate-spin text-emerald-400 text-xl"></i>
            </div>
            <div class="space-y-2">
              <h3 class="text-lg font-black text-white tracking-tight">
                {{ isNewSession ? 'Session Is Starting' : 'Resuming Session' }}
              </h3>
              <p class="text-sm text-slate-300 leading-relaxed">
                {{ isNewSession ? 'Assets are copied for' : 'Loading assets for' }} <span class="font-bold text-emerald-300">{{ displayAdventureTitle }}</span>.
                Please wait a moment.
              </p>
              <p class="text-[11px] uppercase tracking-[0.18em] text-slate-500 font-bold">
                {{ isNewSession ? 'Preventing duplicate starts...' : 'Establishing connection...' }}
              </p>
            </div>
          </div>
        </div>
      </div>
    </Teleport>

  
    <!-- TOAST NOTIFICATIONS -->
    <GameNotificationsOverlay
      :notifications="notifications"
      @dismiss="removeNotification"
    />
  </main>
</template>

<style scoped>
/* Sidebar Scrollbar */
.custom-scrollbar::-webkit-scrollbar { width: 4px; }
.custom-scrollbar::-webkit-scrollbar-track { background: rgba(0,0,0,0.1); }
.custom-scrollbar::-webkit-scrollbar-thumb { background: rgba(255, 255, 255, 0.05); border-radius: 4px; }
.custom-scrollbar::-webkit-scrollbar-thumb:hover { background: rgba(255, 255, 255, 0.1); }

/* Ensure RPG Awesome icons render correctly */
.ra {
  font-family: 'rpgawesome' !important;
  display: inline-block;
  line-height: 1;
  vertical-align: middle;
}

.selection-mode {
  cursor: crosshair !important;
}

.selection-mode .cursor-help {
  cursor: crosshair !important;
}

</style>

