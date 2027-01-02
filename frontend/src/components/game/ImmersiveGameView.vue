<script setup lang="ts">
/**
 * ImmersiveGameView — Aesthetic Comic-Style RPG View
 *
 * Immersive full-scene view orchestrating:
 * - Full-screen scene background with atmospheric overlays
 * - Top header with scene details, tracked quest, clock, and speech controls
 * - Left character stage with portrait cards and active speaker auras
 * - Center story area with tabs (Story, Passages, Discoveries, System) and scene switches;
 *   the Story tab holds the comic feed: one page per scene, endless within it (chapter dividers)
 * - Dialog skin (data-skin) resolved from player preference, adventure theme and tone
 * - Bottom action bar and user input with speech-to-text voice recording
 * - "story-end" slot rendered after the latest exchange (e.g. an inline choice dialog)
 */
import SceneBackdrop from '@/components/game/SceneBackdrop.vue'
import { ref, computed, toRef, watch, nextTick } from 'vue'
import type { ChatMessage, SequenceDetail } from '@/types'
import type { ConnectionStatus } from '@/composables/useGameSocket'
import { getImageUrl } from '@/utils/game_icons'
import { useComicTurns } from '@/composables/useComicTurns'
import ImmersiveHeader from './immersive/ImmersiveHeader.vue'
import ImmersiveCharacterStage from './immersive/ImmersiveCharacterStage.vue'
import ImmersiveStoryTabs from './immersive/ImmersiveStoryTabs.vue'
import StoryTabPanel from './immersive/tabs/StoryTabPanel.vue'
import SceneImageViewer from './immersive/SceneImageViewer.vue'
import HoverRevealHeader from './immersive/HoverRevealHeader.vue'
import SpeechControls from './immersive/SpeechControls.vue'
import ImmersiveStoryFeed from './immersive/ImmersiveStoryFeed.vue'
import SessionMenuHead from './immersive/SessionMenuHead.vue'
import { useSessionMenu } from '@/composables/useSessionMenu'
import ActionBarReveal from './immersive/ActionBarReveal.vue'
import ImmersiveActionBar from './immersive/ImmersiveActionBar.vue'
import ImmersiveInputBar from './immersive/ImmersiveInputBar.vue'
import TalentMenu from '@/components/game/TalentMenu.vue'
import SceneTransitionOverlay from './immersive/SceneTransitionOverlay.vue'
import ReadingHelpCard from './immersive/ReadingHelpCard.vue'
import PlayAgentPanel from './immersive/PlayAgentPanel.vue'
import PlayAgentMiniDock from './immersive/PlayAgentMiniDock.vue'
import PlayAgentTab from './immersive/PlayAgentTab.vue'
import { usePlayAgent } from '@/composables/usePlayAgent'
import { useNotifications } from '@/composables/useNotifications'
import SceneSidebar from './immersive/SceneSidebar.vue'
import { useMediaQuery } from '@/composables/useMediaQuery'
import { useCompactDock } from '@/composables/useViewport'
import { useSceneSidebar } from '@/skins/useSceneSidebar'
import type { SettingsTabId } from './settings/types'
import type { SheetTabId } from './sheet/types'
import { useStoryTabs } from './immersive/tabs/useStoryTabs'
import { useGameShortcuts } from './immersive/useGameShortcuts'
import { useTextDensity } from '@/skins/useTextDensity'
import { useTextScale } from '@/skins/useTextScale'
import { useSheetSkin } from '@/skins/useSheetSkin'
import AwardUnlockedOverlay from './immersive/AwardUnlockedOverlay.vue'

const props = defineProps<{
  messages: ChatMessage[]
  /** The server has older messages than the loaded ones (the feed loads them on scroll). */
  hasOlderMessages?: boolean
  loadOlderMessages?: () => Promise<void>
  /** Scene id -> scene metadata, for the feed's scene dividers. */
  sceneNodes?: Record<string, any>
  /** Sequence id -> title, for the feed's chapter dividers. */
  sequenceTitles?: Record<string, string>
  sequenceDetails?: Record<string, SequenceDetail>
  /** The adventure's awards (title, tier, description) for the award-unlocked overlay. */
  awards?: any[]
  status: ConnectionStatus
  npcMetadata: Record<string, any>
  entities: any[]
  inventory: any[]
  sceneExits: any[]
  sceneSwitches: any[]
  items: any[]
  trackedQuest?: any
  statusText?: string
  showDebugLog?: boolean
  debugLogs?: { timestamp: string; content: string }[]
  inventoryGlow?: boolean
  mapGlow?: boolean
  questGlow?: boolean
  activeActionId?: string | null
  mode?: 'rpg' | 'story' | 'chat'
  inputLocked?: boolean
  sheet?: any
  gameId?: string
  currentSceneImage?: string | null
  adventureImage?: string | null
  currentSceneName?: string | null
  currentSceneDescription?: string | null
  promptSuggestions?: string[]
  exp?: number
  gameTime?: { dateShort: string; time: string } | null
  clockTick?: boolean
  isCheckpointSaving?: boolean
  exitTraversalBusy?: string
  isSceneTransitioning?: boolean
  dynamicInterlude?: {
    quote: string
    speaker_name?: string
    speaker_role?: string
    speaker?: string
    image_url?: string | null
  } | null
  sceneTransitionTarget?: {
    label: string
    targetSceneName: string
    targetSceneId?: string
    targetSceneImage?: string | null
    isRegionChange?: boolean
    targetRegionName?: string | null
    travelMinutes?: number | null
    travelLabel?: string | null
  } | null
  exitUnlockBusy?: boolean
  turnError?: { message: string; action: string } | null
  worldMemories?: any[]
  activeSequence?: any | null
  adventureTitle?: string | null
  /** A choice dialog or unlock prompt waits for the player at the end of the story feed. */
  hasInlinePrompt?: boolean
  /** Listening mode is on: the NPCs present keep talking with each other. */
  listeningActive?: boolean
  /** Someone here can talk, so the listen button next to the input is offered. */
  listenAvailable?: boolean
  /** Another layer (fight, cut-scene, dialog, ...) owns the keyboard. */
  shortcutsBlocked?: boolean
}>()

const emit = defineEmits<{
  send: [content: string]
  retryTurn: []
  cancelTurnError: []
  openSheet: [tab?: SheetTabId]
  openMap: []
  openQuests: []
  openChronicles: []
  openMemories: []
  openSettings: [tab?: SettingsTabId]
  openDebug: []
  openHint: []
  openRest: []
  toggleListening: []
  npcHover: [entityOrName: any, event: MouseEvent]
  npcLeave: []
  itemHover: [item: any, event: MouseEvent]
  itemLeave: []
  takeDirect: [entity: any]
  npcContextmenu: [entity: any, event: MouseEvent]
  itemContextmenu: [item: any, event: MouseEvent]
  selectAction: [actionId: string | null]
  npcClick: [name: string]
  itemClick: [item: any]
  traverseExit: [exit: any]
  switchFlip: [entity: any]
  exitSession: []
  backToMenu: []
}>()

// --- State: Scene Image & Fallbacks ---
const brokenImages = ref<Record<string, boolean>>({})
const handleImageError = (path?: string | null) => {
  if (!path) return
  brokenImages.value[path] = true
}
const showImage = (path?: string | null) => {
  return !!path && !brokenImages.value[path]
}

const activeSceneImageUrl = computed(() => {
  if (props.currentSceneImage && showImage(props.currentSceneImage)) {
    return getImageUrl(props.currentSceneImage)
  }
  if (props.adventureImage && showImage(props.adventureImage)) {
    return getImageUrl(props.adventureImage)
  }
  return null
})

// Full-screen view of the scene artwork (opened from the header).
const showSceneImage = ref(false)

const transitionSceneImageUrl = computed(() => {
  const path = props.sceneTransitionTarget?.targetSceneImage
  if (path && showImage(path)) return getImageUrl(path)
  // Narrative-driven transitions: the scene_transition event already applied the new scene image.
  if (props.isSceneTransitioning && props.currentSceneImage && showImage(props.currentSceneImage)) {
    return getImageUrl(props.currentSceneImage)
  }
  return null
})

// --- State: Turn Evaluation & Input Blocking ---
const isGmWorking = computed(() => props.status === 'connecting' || props.status === 'loading')
// Also true while input is locked for other reasons (open choice dialog, finished game).
const isEvaluating = computed(() => isGmWorking.value || !!props.inputLocked)

// Keep the action buttons visible while one of them glows for new content.


const canSendInput = computed(() => {
  return (
    (props.status === 'connected' || props.status === 'completed') &&
    !props.inputLocked &&
    !isEvaluating.value &&
    !props.sheet?.agent_active
  )
})

// --- Comic Turns Composable ---
const {
  gameTurns,
  activeTurnIndex,
  activeSpeakers,
  npcs,
  getEntityForHover,
} = useComicTurns({
  messages: toRef(props, 'messages'),
  entities: toRef(props, 'entities'),
  npcMetadata: toRef(props, 'npcMetadata'),
  sheet: toRef(props, 'sheet'),
})

// --- Play-Agent: floating controls (minimizable; a tab on phones) and the Auto-Play card ---
const {
  isMinimized: playAgentMinimized,
  setMinimized: setPlayAgentMinimized,
  start: startPlayAgent,
  sendInstruction: sendAgentInstruction,
} = usePlayAgent()
const { addNotification } = useNotifications()

// While the agent plays, the chat input talks to the agent (also during a running step).
const canSendChat = computed((): boolean => {
  if (!props.sheet?.agent_active) return canSendInput.value
  const running = ['connected', 'completed', 'loading', 'connecting'].includes(props.status)
  return running && !props.inputLocked
})

const AGENT_COMMANDS = ['/playagent', '/play-agent', '/help']
const INSTRUCT_COMMAND = '/instruct'

/**
 * Chat input while the Play-Agent plays: plain text and `/instruct <text>` become its
 * instruction, `/playagent ...` runs as usual, other commands wait until the player is back.
 * Returns true when the input was handled here.
 */
function routeToPlayAgent(content: string): boolean {
  const text = content.trim()
  const [head = '', ...rest] = text.split(/\s+/)
  const command = head.toLowerCase()
  if (AGENT_COMMANDS.includes(command)) return false
  if (command === INSTRUCT_COMMAND) {
    if (!rest.length) return false
    void sendAgentInstruction(rest.join(' '))
    return true
  }
  if (text.startsWith('/')) {
    addNotification('While the Play-Agent plays, use /instruct <text>, /help or /playagent.', 'info')
    return true
  }
  void sendAgentInstruction(text)
  return true
}

// --- Dialog skin ---
const { textDensity } = useTextDensity()
const { textScale } = useTextScale()
const { activeSkin, skinStyle } = useSheetSkin(() => props.sheet)

// --- Story tabs ---
// Wide screens show passages, discoveries and switches in a right-hand column (unless turned off in
// the settings); narrower ones keep them in the tab bar.
const isWideScreen = useMediaQuery('(min-width: 1024px)')
// Phones have no room for a floating Play-Agent panel: its controls are a tab there.
const isPhone = useCompactDock()
const agentTabbed = computed(() => isPhone.value && Boolean(props.sheet?.agent_active))
const { sceneSidebarEnabled } = useSceneSidebar()
const sidebarDocked = computed(() => isWideScreen.value && sceneSidebarEnabled.value)
const {
  activeStoryTab,
  sceneExits,
  sceneItems,
  systemLog,
  hasLockedExits,
  unseenSystem,
  unseenItems,
  systemSeenAtOpen,
  showStory,
  showTurnInStory,
} = useStoryTabs({
  sceneExits: () => (Array.isArray(props.sceneExits) ? props.sceneExits : []),
  items: () => (Array.isArray(props.items) ? props.items : []),
  systemMessages: computed(() => gameTurns.value.flatMap((turn) => turn.systemMessages)),
  docked: () => sidebarDocked.value,
  agentTabbed: () => agentTabbed.value,
})

const agentTabOpen = computed({
  get: () => activeStoryTab.value === 'agent',
  set: (open: boolean) => {
    activeStoryTab.value = open ? 'agent' : 'story'
  },
})

/** Auto-Play card: starts the agent, or shows its controls while it already plays. */
function openPlayAgent(): void {
  if (agentTabbed.value) {
    agentTabOpen.value = true
    return
  }
  void startPlayAgent()
}

// Any action that starts a turn (item click, context menu, take) shows its outcome in the story.
// A turn in flight is status 'connecting' ('loading' is only the initial session load).
watch(() => props.status, (status, previous) => {
  if (status !== 'connecting' || previous === 'connecting') return
  if (showTurnInStory()) storyFeedRef.value?.showLatest()
})

// Choice dialogs and unlock prompts are answered inline at the end of the latest scene.
watch(() => props.hasInlinePrompt, (pending) => {
  if (!pending) return
  if (showTurnInStory()) storyFeedRef.value?.showLatest()
})

function handleTraverseExit(exit: any) {
  showStory()
  emit('traverseExit', exit)
}

const sessionMenuItems = useSessionMenu({
  hasSceneImage: () => Boolean(activeSceneImageUrl.value),
  viewSceneImage: () => {
    showSceneImage.value = true
  },
  openSettings: () => emit('openSettings', 'memory'),
  exitSession: () => emit('exitSession'),
})

const actionRevealRef = ref<InstanceType<typeof ActionBarReveal> | null>(null)
const actionBarRef = ref<InstanceType<typeof ImmersiveActionBar> | null>(null)

// Input Bar Template Ref
const inputBarRef = ref<InstanceType<typeof ImmersiveInputBar> | null>(null)

const storyFeedRef = ref<InstanceType<typeof ImmersiveStoryFeed> | null>(null)

useGameShortcuts({
  scrollToLatestMessage: () => {
    showStory()
    // Wait for the story tab to render before jumping.
    void nextTick(() => requestAnimationFrame(() => storyFeedRef.value?.scrollToLatestExchange()))
  },
  focusInput: () => inputBarRef.value?.focus(),
})

function handleSend(content: string) {
  if (props.sheet?.agent_active && routeToPlayAgent(content)) return
  showStory()
  emit('send', content)
  storyFeedRef.value?.showLatest()
}

function handleNpcClick(npc: any) {
  // The hero portrait (stage card or story avatar) opens the hero dialog on its Hero tab.
  if (npc.id === 'PLAYER') {
    emit('openSheet', 'hero')
    return
  }
  if (!canSendInput.value) return
  emit('npcClick', npc.name)
  inputBarRef.value?.setInputText(`/say to ${npc.name}: `)
}

function handleSuggestionSelect(suggestion: string) {
  inputBarRef.value?.setInputText(suggestion)
}

function handleSuggestionShuffle() {
  emit('send', '/shuffle')
}

defineExpose({
  setInputText: (text: string) => {
    inputBarRef.value?.setInputText(text)
  },
  appendText: (text: string) => {
    inputBarRef.value?.appendText(text)
  },
  toggleSayPrefix: () => {
    inputBarRef.value?.toggleSayPrefix()
  },
})
</script>

<template>
  <div
    class="tw-skin relative w-full h-full flex flex-col justify-between overflow-hidden select-none bg-slate-950 font-sans"
    :data-skin="activeSkin"
    :data-density="textDensity"
    :style="[skinStyle, { '--tw-text-scale': textScale }]"
  >
    <!-- 1. FULL VIEW SCENE BACKGROUND -->
    <div class="absolute inset-0 z-0 overflow-hidden pointer-events-none">
      <SceneBackdrop
        v-if="activeSceneImageUrl"
        :src="activeSceneImageUrl"
        :scene-id="props.sheet?.scene_id"
        @error="handleImageError(props.currentSceneImage || props.adventureImage)"
      />
      <div v-else class="w-full h-full bg-gradient-to-b from-slate-900 via-slate-950 to-black"></div>

      <!-- Atmospheric overlays -->
      <div class="tw-scene-shade"></div>
      <div class="tw-scene-tint"></div>
    </div>

    <!-- 2. TOP ATMOSPHERIC HEADER BAR (shown on hover unless pinned) -->
    <HoverRevealHeader>
      <ImmersiveHeader
        :game-time="props.gameTime"
        :clock-tick="props.clockTick"
        :exp="props.exp"
        :scene-name="props.currentSceneName || props.sheet?.current_scene"
        :active-sequence="props.activeSequence"
        :adventure-title="props.sheet?.adventure_title"
        :creator="props.sheet?.creator"
        :copyright="props.sheet?.copyright"
        :tracked-quest="props.trackedQuest"
        :mode="props.mode"
        :debug-mode="!!props.sheet?.debug_mode"
        :has-scene-image="Boolean(activeSceneImageUrl)"
        :progression-mode="props.sheet?.sequence_progression_mode || props.activeSequence?.progression_mode"
        @view-scene-image="showSceneImage = true"
        @open-chronicles="emit('openChronicles')"
        @open-quests="emit('openQuests')"
        @open-memories="emit('openMemories')"
        @open-settings="(tab?: SettingsTabId) => emit('openSettings', tab)"
        @open-debug="emit('openDebug')"
        @exit-session="emit('exitSession')"
      >
        <template #audio>
          <slot name="header-audio" />
        </template>
      </ImmersiveHeader>
    </HoverRevealHeader>

    <!-- 3. MAIN INTERACTIVE STAGE AREA -->
    <!-- No row gap: the stage's scrollbar gutter and the feed's left padding already separate it from the story; the right panels keep their own margin. -->
    <div class="relative z-10 flex-grow min-h-0 flex flex-col sm:flex-row p-2 sm:p-3 lg:p-4 xl:p-6 overflow-hidden">
      <!-- 3A. LEFT / CHARACTER STAGE -->
      <ImmersiveCharacterStage
        :npcs="npcs"
        :active-speakers="activeSpeakers"
        :active-turn-index="activeTurnIndex"
        @npc-click="handleNpcClick"
        @npc-hover="(npc, event) => emit('npcHover', getEntityForHover(npc), event)"
        @npc-leave="emit('npcLeave')"
        @npc-contextmenu="(npc, event) => emit('npcContextmenu', npc, event)"
      />

      <!-- 3B. CENTER / STORY AREA WITH SCENE HOTSPOTS & COMIC FEED -->
      <main class="flex-1 flex flex-col justify-between min-h-0 relative overflow-hidden">
        <!-- Award earned during play: glowing card at the top of the story area for a few seconds -->
        <AwardUnlockedOverlay :messages="props.messages" :awards="props.awards" />
        <div class="flex items-start gap-1.5 shrink-0">
          <ImmersiveStoryTabs
            class="flex-1 min-w-0"
            v-model="activeStoryTab"
            :exit-count="sceneExits.length"
            :has-locked-exits="hasLockedExits"
            :item-count="sceneItems.length"
            :unseen-items="unseenItems"
            :system-count="systemLog.length"
            :unseen-system="unseenSystem"
            :scene-switches="props.sceneSwitches || []"
            :is-evaluating="isEvaluating"
            :docked="sidebarDocked"
            @switch-flip="(sw) => emit('switchFlip', sw)"
            @switch-contextmenu="(sw, event) => emit('itemContextmenu', sw, event)"
          />
          <PlayAgentTab v-if="agentTabbed" v-model:open="agentTabOpen" class="ml-auto" />
        </div>

        <PlayAgentPanel v-if="activeStoryTab === 'agent'" tabbed @minimize="showStory" />
        <StoryTabPanel
          v-else-if="activeStoryTab !== 'story'"
          :tab="activeStoryTab"
          :scene-exits="sceneExits"
          :items="sceneItems"
          :system-messages="systemLog"
          :system-seen-count="systemSeenAtOpen"
          :current-scene-name="props.currentSceneName || props.sheet?.current_scene"
          :is-evaluating="isEvaluating"
          :turn-error="props.turnError"
          @traverse-exit="handleTraverseExit"
          @exit-hover="(entity, event) => emit('npcHover', entity, event)"
          @exit-leave="emit('npcLeave')"
          @item-click="(item) => emit('itemClick', item)"
          @item-hover="(item, event) => emit('itemHover', item, event)"
          @item-leave="emit('itemLeave')"
          @item-contextmenu="(item, event) => emit('itemContextmenu', item, event)"
          @take-direct="(item) => emit('takeDirect', item)"
        />

        <ImmersiveStoryFeed
          ref="storyFeedRef"
          v-show="activeStoryTab === 'story'"
          :pages="gameTurns"
          :has-older-messages="props.hasOlderMessages"
          :load-older-messages="props.loadOlderMessages"
          :scene-nodes="props.sceneNodes"
          :sequence-titles="props.sequenceTitles"
          :sequence-details="props.sequenceDetails"
          :is-evaluating="isGmWorking"
          :status-text="props.statusText"
          :sheet="props.sheet"
          :entities="props.entities"
          :current-scene-description="props.currentSceneDescription"
          :npc-metadata="props.npcMetadata"
          :game-id="props.gameId"
          :turn-error="props.turnError"
          @retry-turn="emit('retryTurn')"
          @cancel-turn-error="emit('cancelTurnError')"
          @open-sheet="emit('openSheet', 'hero')"
          @npc-click="(name) => handleNpcClick({ name })"
          @item-click="(item) => emit('itemClick', item)"
          @take-direct="(item) => emit('takeDirect', item)"
          @npc-hover="(entity, event) => emit('npcHover', entity, event)"
          @npc-leave="emit('npcLeave')"
          @npc-contextmenu="(entity, event) => emit('npcContextmenu', entity, event)"
          @back-to-menu="emit('backToMenu')"
          @load-save="emit('openChronicles')"
        >
          <template #after-exchanges>
            <slot name="story-end" />
          </template>
        </ImmersiveStoryFeed>
      </main>

      <!-- 3C. RIGHT / SCENE SIDEBAR (wide screens) -->
      <SceneSidebar
        v-if="sidebarDocked"
        class="ml-2 sm:ml-3 lg:ml-4"
        :scene-exits="sceneExits"
        :items="sceneItems"
        :scene-switches="props.sceneSwitches || []"
        :current-scene-name="props.currentSceneName || props.sheet?.current_scene"
        :is-evaluating="isEvaluating"
        @switch-flip="(sw) => emit('switchFlip', sw)"
        @switch-contextmenu="(sw, event) => emit('itemContextmenu', sw, event)"
        @traverse-exit="handleTraverseExit"
        @exit-hover="(entity, event) => emit('npcHover', entity, event)"
        @exit-leave="emit('npcLeave')"
        @item-click="(item) => emit('itemClick', item)"
        @item-hover="(item, event) => emit('itemHover', item, event)"
        @item-leave="emit('itemLeave')"
        @item-contextmenu="(item, event) => emit('itemContextmenu', item, event)"
        @take-direct="(item) => emit('takeDirect', item)"
      />

      <!-- 3D. PLAY-AGENT CONTROLS: float over the stage so the story keeps its full width -->
      <template v-if="props.sheet?.agent_active && !agentTabbed">
        <PlayAgentMiniDock
          v-if="playAgentMinimized"
          class="absolute bottom-2 right-2 sm:bottom-3 sm:right-3 z-30 max-h-[calc(100%_-_1rem)] overflow-y-auto tw-agent-scroll"
        />
        <PlayAgentPanel
          v-else
          class="absolute top-2 right-2 sm:top-3 sm:right-3 z-30 max-h-[calc(100%_-_1rem)] sm:max-h-[calc(100%_-_1.5rem)]"
          @minimize="setPlayAgentMinimized(true)"
        />
      </template>
    </div>

    <!-- 4. BOTTOM ACTION BAR & USER INPUT -->
    <footer class="tw-footer relative z-20 flex flex-col bg-slate-950/55 backdrop-blur-xl border-t border-slate-800/90 shadow-[0_-10px_30px_rgba(0,0,0,0.8)] shrink-0">
      <!-- Speech playback controls float centered above the footer while something is read aloud
           (the right corner belongs to the story feed's "scroll to latest" button). -->
      <div class="absolute bottom-full left-1/2 -translate-x-1/2 mb-3 z-30 max-w-[calc(100%-1.5rem)]">
        <SpeechControls />
      </div>

      <!-- Action buttons slide in while the pointer is between the footer's top edge and the chat
           input, or with their key. Touch devices show and hide them with a handle. -->
      <ActionBarReveal
        ref="actionRevealRef"
        :blocked="props.shortcutsBlocked"
        :has-news="props.questGlow || props.mapGlow || props.inventoryGlow"
        @select-slot="(index) => actionBarRef?.activateSlot(index)"
        @hidden="actionBarRef?.closePopups()"
      >
        <ImmersiveActionBar
          ref="actionBarRef"
          :inventory="props.inventory"
          :tracked-quest="props.trackedQuest"
          :inventory-glow="props.inventoryGlow"
          :map-glow="props.mapGlow"
          :quest-glow="props.questGlow"
          :prompt-suggestions="props.promptSuggestions"
          :world-memories="props.worldMemories"
          :can-send-input="canSendInput"
          :debug-mode="!!props.sheet?.debug_mode"
          :game-time="props.gameTime"
          :clock-tick="props.clockTick"
          :exp="props.exp"
          :hero-image="props.sheet?.profile_image"
          :agent-active="!!props.sheet?.agent_active"
          :can-rest="!!props.sheet?.can_rest && !props.inputLocked"
          :can-start-agent="props.status === 'connected' && !props.inputLocked"
          :listen-available="!!props.listenAvailable"
          :listening-active="!!props.listeningActive"
          :session-items="sessionMenuItems"
          @open-quests="emit('openQuests')"
          @open-map="emit('openMap')"
          @open-sheet="emit('openSheet')"
          @open-chronicles="emit('openChronicles')"
          @open-hint="emit('openHint')"
          @open-rest="emit('openRest')"
          @toggle-listening="emit('toggleListening')"
          @open-memories="emit('openMemories')"
          @open-debug="emit('openDebug')"
          @open-play-agent="openPlayAgent"
          @used="actionRevealRef?.release()"
          @select-suggestion="handleSuggestionSelect"
          @shuffle-suggestions="handleSuggestionShuffle"
        >
          <template #more-head>
            <SessionMenuHead
              :scene-name="props.currentSceneName || props.sheet?.current_scene"
              :active-sequence="props.activeSequence"
              :game-time="props.gameTime"
              :exp="props.exp"
            >
              <template #audio>
                <slot name="header-audio" />
              </template>
            </SessionMenuHead>
          </template>
        </ImmersiveActionBar>
      </ActionBarReveal>

      <ImmersiveInputBar
        ref="inputBarRef"
        class="tw-input-bar"
        :can-send-input="canSendChat"
        :is-evaluating="isEvaluating"
        :status-text="props.statusText"
        :locked-text="props.status === 'game_over' && props.inputLocked ? 'Game over: this story has ended. Load a save to play on.' : ''"
        :agent-active="props.sheet?.agent_active"
        :debug-mode="!!props.sheet?.debug_mode"
        :entities="props.entities"
        :inventory="props.inventory"
        :sheet="props.sheet"
        :turn-error="props.turnError"
        :listen-available="!!props.listenAvailable"
        :listening-active="!!props.listeningActive"
        @send="handleSend"
        @toggle-listening="emit('toggleListening')"
        @retry-turn="emit('retryTurn')"
        @cancel-turn-error="emit('cancelTurnError')"
      >
        <template #leading>
          <TalentMenu
            :sheet="props.sheet"
            :entities="props.entities"
            :disabled="!canSendInput"
            @use="handleSend"
          />
        </template>
      </ImmersiveInputBar>
    </footer>

    <!-- 5. CINEMATIC SCENE TRANSITION CURTAIN (covers the whole game view, header and footer included) -->
    <SceneTransitionOverlay
      :active="Boolean(props.isSceneTransitioning || props.exitTraversalBusy)"
      :target-scene-name="props.sceneTransitionTarget?.targetSceneName"
      :exit-label="props.sceneTransitionTarget?.label"
      :status-text="props.statusText"
      :background-image-url="transitionSceneImageUrl"
      :interlude="props.dynamicInterlude"
      :is-region-change="Boolean(props.sceneTransitionTarget?.isRegionChange)"
      :target-region-name="props.sceneTransitionTarget?.targetRegionName"
      :travel-minutes="props.sceneTransitionTarget?.travelMinutes"
      :travel-label="props.sceneTransitionTarget?.travelLabel"
    />

    <SceneImageViewer
      v-if="showSceneImage && activeSceneImageUrl"
      :image-url="activeSceneImageUrl"
      :scene-name="props.currentSceneName || props.sheet?.current_scene"
      @close="showSceneImage = false"
    />
    <ReadingHelpCard />
  </div>
</template>

<style scoped>
/* On-screen keyboard open (the viewport shrinks with it): leave the room to the story and the input. */
@media (max-width: 639px) and (max-height: 480px) {
  .tw-action-reveal,
  :deep(.tw-stage--strip) {
    display: none;
  }
}

/* Phones held sideways: buttons and input share one row, so the story keeps some height. */
@media (min-width: 640px) and (max-height: 480px) {
  .tw-footer {
    flex-direction: row;
    align-items: center;
  }

  .tw-footer > .tw-action-reveal {
    flex: none;
  }

  .tw-footer > .tw-action-reveal :deep(.reveal-body) {
    grid-template-rows: 1fr;
    opacity: 1;
  }

  .tw-footer > .tw-action-reveal :deep(.reveal-body > *) {
    overflow: visible;
  }

  .tw-footer > .tw-input-bar {
    flex: 1;
    min-width: 0;
    padding: 0.4rem 0.5rem 0.4rem 0;
  }
}
</style>
