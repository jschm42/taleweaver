<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  FastForward,
  Maximize2,
  MessageSquareQuote,
  Minimize2,
  Sparkles,
  Volume2,
  VolumeX,
  X,
} from 'lucide-vue-next'
import CardDuelBoard from '@/components/portal/cards/CardDuelBoard.vue'
import { useArenaMusic } from '@/composables/useArenaMusic'
import type { DuelPreferences } from '@/composables/useDuelPreferences'
import { useToast } from '@/composables/useToast'
import { audioService } from '@/services/audioService'
import { cardsService } from '@/services/cardsService'
import { provideDialogSkin } from '@/skins/dialogSkin'
import { audioDuck, audioMuted } from '@/store/audioPreferences'
import { configState } from '@/store/config'
import type { DuelAction, DuelView } from '@/types/cards'

/** A running duel over the whole window, in its own arena or the plain design of the lobby. */
const DUEL_AUDIO_DUCK = 0.55

const duel = defineModel<DuelView>('duel', { required: true })
const props = defineProps<{
  preferences: DuelPreferences
  /** A rematch is being set up. */
  starting: boolean
}>()
const emit = defineEmits<{ rematch: []; leave: [] }>()

const toast = useToast()
const { fast, autoTts, fighterTts, arenaStyle } = props.preferences
const skin = computed(() => duel.value.arena?.style ?? arenaStyle.value)
provideDialogSkin({ activeSkin: skin, skinStyle: computed(() => ({})) })
useArenaMusic(() => duel.value.arena)

const sending = ref(false)
const arenaPlaying = ref(false)
/** The opponent weighs its turn, which takes a moment when it plays in character. */
const thinking = ref(false)
const busy = computed(() => sending.value || props.starting)
const prefersReducedMotion = ref(false)
const isBrowserFullscreen = ref(false)
const canUseBrowserFullscreen = Boolean(document.fullscreenEnabled)
const motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)')

const isPlayerTurn = computed(() => duel.value.match.active_side === 'player' && !arenaPlaying.value)
const turnLabel = computed(() => {
  if (duel.value.match.phase === 'finished') return duel.value.status
  if (thinking.value) return 'thinking'
  if (arenaPlaying.value || busy.value) return 'resolving'
  return duel.value.match.active_side === 'player' ? 'your move' : 'opponent'
})

function toggleAudioMute(): void {
  audioMuted.value = !audioMuted.value
  if (!audioMuted.value) audioService.unlock()
}

async function toggleBrowserFullscreen(): Promise<void> {
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
    else await document.documentElement.requestFullscreen()
  } catch {
    // Fullscreen rejected by browser.
  }
}

function onFullscreenChange(): void {
  isBrowserFullscreen.value = Boolean(document.fullscreenElement)
}

function onMotionChange(): void {
  prefersReducedMotion.value = motionQuery.matches
}

async function send(request: () => Promise<DuelView>, failure: string): Promise<void> {
  sending.value = true
  try {
    duel.value = await request()
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : failure)
  } finally {
    sending.value = false
  }
}

async function handleAction(action: DuelAction): Promise<void> {
  thinking.value = action.kind === 'end_turn' && Boolean(duel.value.in_character)
  await send(() => cardsService.sendAction(duel.value.id, action), 'Move failed.')
  thinking.value = false
}

function handleRemark(message: string): Promise<void> {
  return send(() => cardsService.sendRemark(duel.value.id, message), 'Could not send the remark.')
}

watch(
  () => audioService.lastError.value,
  (message) => {
    if (message) toast.error(message)
  },
)

onMounted(() => {
  audioDuck.value = DUEL_AUDIO_DUCK
  audioService.unlock()
  onMotionChange()
  motionQuery.addEventListener('change', onMotionChange)
  document.addEventListener('fullscreenchange', onFullscreenChange)
})

onBeforeUnmount(() => {
  motionQuery.removeEventListener('change', onMotionChange)
  document.removeEventListener('fullscreenchange', onFullscreenChange)
  audioService.stop()
  audioDuck.value = 1
  if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined)
})
</script>

<template>
  <Teleport to="body">
    <div
      class="tw-skin tw-combat tw-duel fixed inset-0 z-[180] flex flex-col overflow-hidden"
      :data-skin="skin"
      role="dialog"
      aria-modal="true"
      aria-label="Talewyrd duel"
      @pointerdown.passive="audioService.unlock()"
    >
      <header class="tw-combat-header relative flex shrink-0 flex-wrap items-center gap-x-3 gap-y-2 border-b px-4 py-3 sm:px-6">
        <h2 class="tw-combat-title flex items-center gap-2 text-sm font-black sm:text-base">
          <Sparkles class="h-4 w-4" aria-hidden="true" /> Talewyrd
        </h2>
        <span class="tw-combat-pill">
          <span class="opacity-70">Round</span>
          <span>{{ duel.match.round_number }}</span>
        </span>
        <span class="tw-combat-pill" :class="isPlayerTurn ? 'tw-combat-pill--player' : 'tw-combat-pill--enemy'">
          {{ turnLabel }}
        </span>
        <div class="flex-1" />
        <button
          type="button"
          class="tw-dialog-icon-button tw-combat-toggle h-7 w-7"
          :aria-label="audioMuted ? 'Unmute music and sound effects' : 'Mute music and sound effects'"
          @click="toggleAudioMute"
        >
          <VolumeX v-if="audioMuted" class="h-3.5 w-3.5" />
          <Volume2 v-else class="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          class="tw-dialog-icon-button tw-combat-toggle gap-1 px-2.5 py-1 text-xs font-bold"
          :aria-pressed="autoTts"
          :title="configState.isTtsEnabled ? 'Toggle automatic speech (Auto-TTS)' : 'TTS is disabled in Admin console → Speech'"
          @click="autoTts = !autoTts"
        >
          <MessageSquareQuote
            class="h-3.5 w-3.5"
            :class="audioService.isGenerating.value || audioService.isPlaying.value ? 'animate-pulse' : ''"
          /> Auto-TTS
        </button>
        <button
          type="button"
          class="tw-dialog-icon-button tw-combat-toggle gap-1 px-2.5 py-1 text-xs font-bold"
          :aria-pressed="fast"
          @click="fast = !fast"
        >
          <FastForward class="h-3.5 w-3.5" /> Fast
        </button>
        <button
          v-if="canUseBrowserFullscreen"
          type="button"
          class="tw-dialog-icon-button tw-combat-toggle h-7 w-7"
          :aria-label="isBrowserFullscreen ? 'Exit fullscreen' : 'Enter fullscreen'"
          @click="toggleBrowserFullscreen"
        >
          <Minimize2 v-if="isBrowserFullscreen" class="h-3.5 w-3.5" />
          <Maximize2 v-else class="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          class="tw-dialog-icon-button h-7 w-7"
          aria-label="Leave the duel; you can resume it later"
          title="Leave the duel; you can resume it later"
          @click="emit('leave')"
        >
          <X class="h-4 w-4" />
        </button>
      </header>

      <div class="relative flex min-h-0 flex-1 flex-col p-2 sm:p-3">
        <CardDuelBoard
          :key="duel.id"
          :duel="duel"
          :busy="busy"
          :thinking="thinking"
          :fast="fast"
          :auto-tts="autoTts"
          :fighter-tts="fighterTts"
          :reduced-motion="prefersReducedMotion"
          @action="handleAction"
          @remark="handleRemark"
          @rematch="emit('rematch')"
          @back="emit('leave')"
          @playing="arenaPlaying = $event"
        />
      </div>
    </div>
  </Teleport>
</template>
