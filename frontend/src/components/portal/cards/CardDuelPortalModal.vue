<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  FastForward,
  Layers,
  LayoutGrid,
  Maximize2,
  MessageSquareQuote,
  Minimize2,
  Play,
  Sparkles,
  UserRound,
  Volume2,
  VolumeX,
  X,
} from 'lucide-vue-next'
import type {
  AiSkill,
  AiStyle,
  DuelAction,
  DuelListResponse,
  DuelView,
  RulesVariant,
  UserDeckRecord,
} from '@/types/cards'
import type { LibraryCharacter } from '@/types/heroes'
import { cardsService } from '@/services/cardsService'
import { characterLibraryService } from '@/services/characterLibraryService'
import { audioService } from '@/services/audioService'
import { useDialogSkin } from '@/skins/dialogSkin'
import { audioDuck, audioMuted } from '@/store/audioPreferences'
import { configState, refreshConfig } from '@/store/config'
import { useToast } from '@/composables/useToast'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'
import CardDuelBoard from '@/components/portal/cards/CardDuelBoard.vue'

const FAST_STORAGE_KEY = 'taleweaver.talewyrd.fast'
const AUTO_TTS_STORAGE_KEY = 'taleweaver.talewyrd.auto_tts'
const DUEL_AUDIO_DUCK = 0.55

const props = defineProps<{
  open: boolean
  /** An own deck to preselect, e.g. one just installed from the library. */
  deckId?: string
}>()

const emit = defineEmits<{
  (e: 'close'): void
}>()

const router = useRouter()
const toast = useToast()
const { activeSkin, skinStyle } = useDialogSkin()

const loading = ref(false)
const busy = ref(false)
const arenaPlaying = ref(false)
const activeDuel = ref<DuelView | null>(null)
const duelsData = ref<DuelListResponse | null>(null)
const userDecks = ref<UserDeckRecord[]>([])
const starterDecks = ref<UserDeckRecord[]>([])
const characters = ref<LibraryCharacter[]>([])

const variant = ref<RulesVariant>('quick')
const playerDeckId = ref('')
const playerCharacterId = ref('')
const opponentCharacterId = ref('')
const opponentDeckMode = ref<'favorite' | 'deck' | 'starter' | 'random'>('random')
const opponentDeckId = ref('')
const saveFavoriteDeck = ref(false)
const skill = ref<AiSkill>('adept')
const style = ref<AiStyle>('aggressive')

const fast = ref(readFastPreference())
const autoTts = ref(readStoredAutoTts() ?? defaultAutoTts())
const prefersReducedMotion = ref(false)
const isBrowserFullscreen = ref(false)
const canUseBrowserFullscreen = typeof document !== 'undefined' && Boolean(document.fullscreenEnabled)
let motionQuery: MediaQueryList | null = null

function readFastPreference(): boolean {
  try {
    return window.localStorage.getItem(FAST_STORAGE_KEY) === '1'
  } catch {
    return false
  }
}

function readStoredAutoTts(): boolean | null {
  try {
    const raw = window.localStorage.getItem(AUTO_TTS_STORAGE_KEY)
    if (raw === '1') return true
    if (raw === '0') return false
  } catch {
    // Ignore storage errors.
  }
  return null
}

function defaultAutoTts(): boolean {
  return Boolean(configState.isTtsEnabled && audioService.autoSpeechEnabled.value)
}

function setAutoTts(enabled: boolean): void {
  autoTts.value = enabled
  try {
    window.localStorage.setItem(AUTO_TTS_STORAGE_KEY, enabled ? '1' : '0')
  } catch {
    // Ignore storage errors.
  }
  if (enabled) audioService.unlock()
  else audioService.stop()
}

function toggleFast(): void {
  fast.value = !fast.value
  try {
    window.localStorage.setItem(FAST_STORAGE_KEY, fast.value ? '1' : '0')
  } catch {
    // Ignore storage errors.
  }
}

function toggleAutoTts(): void {
  setAutoTts(!autoTts.value)
}

watch(
  () => configState.isLoaded,
  (loaded) => {
    if (loaded && readStoredAutoTts() === null) {
      autoTts.value = defaultAutoTts()
    }
  },
)

watch(
  () => audioService.lastError.value,
  (message) => {
    if (message && props.open && activeDuel.value) {
      toast.error(message)
    }
  },
)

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

function leaveBrowserFullscreen(): void {
  if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined)
}

function onMotionChange(event: MediaQueryListEvent): void {
  prefersReducedMotion.value = event.matches
}

const allValidDecks = computed(() =>
  [...userDecks.value.filter((d) => d.validation.valid), ...starterDecks.value].filter(
    (d) => d.variant === variant.value,
  ),
)

const selectedPlayerCharacter = computed(
  () => characters.value.find((c) => c.id === playerCharacterId.value) ?? null,
)

const selectedCharacter = computed(
  () => characters.value.find((c) => c.id === opponentCharacterId.value) ?? null,
)

const playerDeckCover = computed(() =>
  getImageUrl(allValidDecks.value.find((d) => d.id === playerDeckId.value)?.cover.image_url),
)

function charPortraitUrl(char: LibraryCharacter | null): string | null {
  const raw = char?.sheet?.profile_image
  return raw && hasRenderableImagePath(raw) ? getImageUrl(raw) : null
}

const opponentStats = computed(() => {
  if (!opponentCharacterId.value || !duelsData.value) return null
  return duelsData.value.stats.by_opponent[opponentCharacterId.value] || null
})

const turnLabel = computed(() => {
  if (!activeDuel.value) return ''
  if (activeDuel.value.match.phase === 'finished') return activeDuel.value.status
  if (arenaPlaying.value || busy.value) return 'resolving'
  return activeDuel.value.match.active_side === 'player' ? 'your move' : 'opponent'
})

watch(
  () => Boolean(props.open && activeDuel.value),
  (inDuel) => {
    audioDuck.value = inDuel ? DUEL_AUDIO_DUCK : 1
    if (inDuel) audioService.unlock()
  },
  { immediate: true },
)

watch(variant, () => {
  const first = allValidDecks.value[0]
  if (first && !allValidDecks.value.some((d) => d.id === playerDeckId.value)) {
    playerDeckId.value = first.id
  }
  if (first && !allValidDecks.value.some((d) => d.id === opponentDeckId.value)) {
    opponentDeckId.value = first.id
  }
})

watch(opponentCharacterId, () => {
  const fav = selectedCharacter.value?.favorite_deck_id
  if (fav && allValidDecks.value.some((d) => d.id === fav)) {
    opponentDeckMode.value = 'favorite'
    opponentDeckId.value = fav
  } else if (opponentDeckMode.value === 'favorite') {
    opponentDeckMode.value = 'random'
  }
})

function preselectDeck(): void {
  const wanted = userDecks.value.find((deck) => deck.id === props.deckId && deck.validation.valid)
  if (!wanted) return
  variant.value = wanted.variant
  playerDeckId.value = wanted.id
}

async function loadLobby(): Promise<void> {
  loading.value = true
  try {
    const [duelsRes, decksRes, charList] = await Promise.all([
      cardsService.listDuels(),
      cardsService.listDecks(),
      characterLibraryService.list(),
    ])
    duelsData.value = duelsRes
    userDecks.value = decksRes.decks
    starterDecks.value = decksRes.starter_decks
    characters.value = charList
    preselectDeck()
    if (!playerDeckId.value && allValidDecks.value[0]) playerDeckId.value = allValidDecks.value[0].id
    if (!opponentDeckId.value && allValidDecks.value[0]) opponentDeckId.value = allValidDecks.value[0].id
    if (!playerCharacterId.value && characters.value[0]) {
      playerCharacterId.value = characters.value[0].id
    }
    if (!opponentCharacterId.value && characters.value[0]) {
      opponentCharacterId.value = (characters.value[1] ?? characters.value[0]).id
    }
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to load Talewyrd lobby.')
  } finally {
    loading.value = false
  }
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      activeDuel.value = null
      void refreshConfig().then(() => {
        if (readStoredAutoTts() === null) autoTts.value = defaultAutoTts()
      })
      void loadLobby()
    } else {
      audioService.stop()
      leaveBrowserFullscreen()
      audioDuck.value = 1
    }
  },
)

onMounted(() => {
  motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)')
  prefersReducedMotion.value = motionQuery.matches
  motionQuery.addEventListener('change', onMotionChange)
  document.addEventListener('fullscreenchange', onFullscreenChange)
})

onBeforeUnmount(() => {
  motionQuery?.removeEventListener('change', onMotionChange)
  document.removeEventListener('fullscreenchange', onFullscreenChange)
  audioService.stop()
  leaveBrowserFullscreen()
  audioDuck.value = 1
})

async function startDuel(): Promise<void> {
  if (!playerDeckId.value || !playerCharacterId.value || !opponentCharacterId.value) return
  if (autoTts.value) audioService.unlock()
  busy.value = true
  try {
    const mode = opponentDeckMode.value
    const resolvedOppDeck =
      mode === 'random'
        ? null
        : mode === 'favorite'
          ? selectedCharacter.value?.favorite_deck_id || opponentDeckId.value
          : opponentDeckId.value
    activeDuel.value = await cardsService.createDuel({
      player_character_id: playerCharacterId.value,
      player_deck_id: playerDeckId.value,
      opponent_character_id: opponentCharacterId.value,
      opponent_deck_mode: mode,
      opponent_deck_id: resolvedOppDeck,
      save_favorite_deck: saveFavoriteDeck.value && mode !== 'random',
      skill: skill.value,
      style: style.value,
      variant: variant.value,
    })
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Could not start duel.')
  } finally {
    busy.value = false
  }
}

async function resumeDuel(id: string): Promise<void> {
  if (autoTts.value) audioService.unlock()
  busy.value = true
  try {
    activeDuel.value = await cardsService.getDuel(id)
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Could not resume duel.')
  } finally {
    busy.value = false
  }
}

async function handleAction(action: DuelAction): Promise<void> {
  if (!activeDuel.value) return
  busy.value = true
  try {
    activeDuel.value = await cardsService.sendAction(activeDuel.value.id, action)
    if (activeDuel.value.match.phase === 'finished') void loadLobby()
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Move failed.')
  } finally {
    busy.value = false
  }
}

async function handleRemark(message: string): Promise<void> {
  if (!activeDuel.value) return
  busy.value = true
  try {
    activeDuel.value = await cardsService.sendRemark(activeDuel.value.id, message)
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Could not send remark.')
  } finally {
    busy.value = false
  }
}

function go(name: 'cards' | 'decks' | 'characters'): void {
  emit('close')
  void router.push({ name })
}
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="tw-skin tw-combat fixed inset-0 z-[180] flex flex-col overflow-hidden bg-[#060c18]"
      :data-skin="activeSkin"
      :style="skinStyle"
      role="dialog"
      aria-modal="true"
      aria-label="Talewyrd Portal Duel"
      @pointerdown.passive="audioService.unlock()"
    >
      <!-- Combat-style header -->
      <header class="tw-combat-header relative shrink-0 px-4 sm:px-6 py-3 border-b flex flex-wrap items-center gap-x-3 gap-y-2">
        <h2 class="tw-combat-title text-sm sm:text-base font-black flex items-center gap-2">
          <Sparkles class="w-4 h-4 text-amber-300" /> Talewyrd
        </h2>
        <span class="rounded-md bg-amber-500/20 border border-amber-300/40 px-2 py-0.5 text-[11px] font-bold text-amber-200">
          Experimental
        </span>
        <template v-if="activeDuel">
          <span class="tw-combat-pill">
            <span class="opacity-70">Round</span>
            <span>{{ activeDuel.match.round_number }}</span>
          </span>
          <span
            class="tw-combat-pill"
            :class="activeDuel.match.active_side === 'player' && !arenaPlaying ? 'tw-combat-pill--player' : 'tw-combat-pill--enemy'"
          >
            {{ turnLabel }}
          </span>
        </template>
        <div class="flex-1" />
        <template v-if="activeDuel">
          <button
            type="button"
            class="tw-dialog-icon-button tw-combat-toggle w-7 h-7"
            :aria-label="audioMuted ? 'Unmute sound effects' : 'Mute sound effects'"
            @click="toggleAudioMute"
          >
            <VolumeX v-if="audioMuted" class="w-3.5 h-3.5 text-rose-400" />
            <Volume2 v-else class="w-3.5 h-3.5 text-emerald-400" />
          </button>
          <button
            type="button"
            class="tw-dialog-icon-button tw-combat-toggle gap-1 px-2.5 py-1 text-xs font-bold"
            :class="autoTts ? 'text-amber-300 border-amber-300/40' : ''"
            :aria-pressed="autoTts"
            :title="configState.isTtsEnabled ? 'Toggle automatic opponent speech (Auto-TTS)' : 'TTS is disabled in Admin console → Speech'"
            @click="toggleAutoTts"
          >
            <MessageSquareQuote
              class="w-3.5 h-3.5"
              :class="audioService.isGenerating.value || audioService.isPlaying.value ? 'animate-pulse' : ''"
            /> Auto-TTS
          </button>
          <button
            type="button"
            class="tw-dialog-icon-button tw-combat-toggle gap-1 px-2.5 py-1 text-xs font-bold"
            :aria-pressed="fast"
            @click="toggleFast"
          >
            <FastForward class="w-3.5 h-3.5" /> Fast
          </button>
          <button
            v-if="canUseBrowserFullscreen"
            type="button"
            class="tw-dialog-icon-button tw-combat-toggle w-7 h-7"
            :aria-label="isBrowserFullscreen ? 'Exit fullscreen' : 'Enter fullscreen'"
            @click="toggleBrowserFullscreen"
          >
            <Minimize2 v-if="isBrowserFullscreen" class="w-3.5 h-3.5" />
            <Maximize2 v-else class="w-3.5 h-3.5" />
          </button>
        </template>
        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-md border border-white/15 bg-white/5 px-2.5 py-1 text-xs font-semibold text-slate-200 hover:bg-white/10"
          @click="go('cards')"
        >
          <LayoutGrid class="w-3.5 h-3.5" /> My cards
        </button>
        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-md border border-white/15 bg-white/5 px-2.5 py-1 text-xs font-semibold text-slate-200 hover:bg-white/10"
          @click="go('decks')"
        >
          <Layers class="w-3.5 h-3.5" /> My decks
        </button>
        <button
          type="button"
          class="w-7 h-7 rounded-md border border-white/10 bg-white/5 flex items-center justify-center text-slate-300 hover:text-white hover:bg-white/10"
          aria-label="Close Talewyrd"
          @click="emit('close')"
        >
          <X class="w-4 h-4" />
        </button>
      </header>

      <!-- Active PixiJS duel -->
      <div v-if="activeDuel" class="relative flex-1 min-h-0 flex flex-col p-2 sm:p-3">
        <CardDuelBoard
          :key="activeDuel.id"
          :duel="activeDuel"
          :busy="busy"
          :fast="fast"
          :auto-tts="autoTts"
          :reduced-motion="prefersReducedMotion"
          @action="handleAction"
          @remark="handleRemark"
          @rematch="startDuel"
          @back="audioService.stop(); activeDuel = null"
          @playing="arenaPlaying = $event"
        />
      </div>

      <!-- Lobby -->
      <div v-else class="flex-1 overflow-y-auto p-4 sm:p-6 max-w-6xl w-full mx-auto space-y-4">
        <div class="rounded-lg border border-amber-300/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-100">
          Experimental preview: rules, cards, and deck formats may still change, and saved decks or
          duels may be reset.
        </div>

        <div v-if="loading" class="text-center py-12 text-sm text-slate-400">
          Loading Talewyrd lobby...
        </div>

        <template v-else>
          <div v-if="duelsData?.active_duels.length" class="space-y-2">
            <div class="text-xs font-bold uppercase text-slate-400">Resume active duel</div>
            <div class="grid grid-cols-1 md:grid-cols-2 gap-2">
              <button
                v-for="d in duelsData.active_duels"
                :key="d.id"
                type="button"
                class="rounded-xl border border-amber-300/30 bg-amber-500/10 p-3 flex items-center justify-between hover:bg-amber-500/15 text-left"
                @click="resumeDuel(d.id)"
              >
                <div>
                  <div class="text-sm font-bold text-white">
                    {{ d.player_name || 'You' }} vs {{ d.opponent_name }}
                  </div>
                  <div class="text-xs text-slate-300">
                    {{ d.player_deck_name }} &middot; Round {{ d.turns_played }} &middot; {{ d.variant }}
                  </div>
                </div>
                <Play class="w-4 h-4 text-amber-300 shrink-0" />
              </button>
            </div>
          </div>

          <div v-if="characters.length === 0" class="rounded-xl border border-white/10 bg-slate-900/70 p-8 text-center space-y-3">
            <UserRound class="w-8 h-8 text-slate-400 mx-auto" />
            <div class="text-sm font-bold text-white">Create a character first</div>
            <p class="text-xs text-slate-400 max-w-md mx-auto">
              Portal duels use characters from &ldquo;My characters&rdquo; for both you and your
              opponent. Their portraits and profiles give each duel its faces and personality.
            </p>
            <button
              type="button"
              class="rounded-md bg-amber-500 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-amber-400"
              @click="go('characters')"
            >
              Open My characters
            </button>
          </div>

          <div v-else class="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div class="lg:col-span-8 rounded-xl border border-white/10 bg-slate-900/70 p-4 space-y-4">
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <label class="space-y-1 text-xs">
                  <span class="font-semibold text-slate-300">Match variant</span>
                  <select
                    v-model="variant"
                    class="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                  >
                    <option value="quick">Quick match (15 cards, 12 Vitality)</option>
                    <option value="standard">Standard (30 cards, 20 Vitality)</option>
                  </select>
                </label>
                <label class="space-y-1 text-xs">
                  <span class="font-semibold text-slate-300">Your deck</span>
                  <div class="flex items-center gap-2">
                    <img
                      v-if="playerDeckCover"
                      :src="playerDeckCover"
                      alt=""
                      class="h-12 w-8 shrink-0 rounded border border-emerald-400/40 object-cover"
                    />
                    <select
                      v-model="playerDeckId"
                      class="flex-1 min-w-0 rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                    >
                      <option v-for="deck in allValidDecks" :key="deck.id" :value="deck.id">
                        {{ deck.name }}{{ deck.is_starter ? ' (Starter)' : '' }}
                      </option>
                    </select>
                  </div>
                </label>
                <label class="space-y-1 text-xs">
                  <span class="font-semibold text-slate-300">Your character (My characters)</span>
                  <div class="flex items-center gap-2">
                    <div class="w-10 h-10 rounded-full overflow-hidden border border-emerald-400/40 bg-slate-950 flex items-center justify-center shrink-0">
                      <img
                        v-if="charPortraitUrl(selectedPlayerCharacter)"
                        :src="charPortraitUrl(selectedPlayerCharacter)!"
                        :alt="selectedPlayerCharacter?.sheet.name || 'Your character'"
                        class="w-full h-full object-cover object-top"
                      />
                      <UserRound v-else class="w-5 h-5 text-emerald-300/60" />
                    </div>
                    <select
                      v-model="playerCharacterId"
                      class="flex-1 min-w-0 rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                    >
                      <option v-for="c in characters" :key="c.id" :value="c.id">
                        {{ c.sheet.name || 'Unnamed' }}
                      </option>
                    </select>
                  </div>
                </label>
                <label class="space-y-1 text-xs">
                  <span class="font-semibold text-slate-300">Opponent (My characters)</span>
                  <div class="flex items-center gap-2">
                    <div class="w-10 h-10 rounded-full overflow-hidden border border-rose-400/40 bg-slate-950 flex items-center justify-center shrink-0">
                      <img
                        v-if="charPortraitUrl(selectedCharacter)"
                        :src="charPortraitUrl(selectedCharacter)!"
                        :alt="selectedCharacter?.sheet.name || 'Opponent'"
                        class="w-full h-full object-cover object-top"
                      />
                      <UserRound v-else class="w-5 h-5 text-rose-300/60" />
                    </div>
                    <select
                      v-model="opponentCharacterId"
                      class="flex-1 min-w-0 rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                    >
                      <option v-for="c in characters" :key="c.id" :value="c.id">
                        {{ c.sheet.name || 'Unnamed' }}
                      </option>
                    </select>
                  </div>
                </label>
                <label class="space-y-1 text-xs sm:col-span-2">
                  <span class="font-semibold text-slate-300">Opponent deck mode</span>
                  <select
                    v-model="opponentDeckMode"
                    class="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                  >
                    <option v-if="selectedCharacter?.favorite_deck_id" value="favorite">
                      Character&rsquo;s favourite deck
                    </option>
                    <option value="random">Random fitting starter</option>
                    <option value="starter">Choose starter deck</option>
                    <option value="deck">Choose one of my decks</option>
                  </select>
                </label>
              </div>

              <div v-if="opponentDeckMode === 'starter' || opponentDeckMode === 'deck'" class="space-y-2">
                <label class="space-y-1 text-xs block">
                  <span class="font-semibold text-slate-300">Opponent deck</span>
                  <select
                    v-model="opponentDeckId"
                    class="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                  >
                    <option
                      v-for="deck in allValidDecks.filter((d) => opponentDeckMode === 'starter' ? d.is_starter : !d.is_starter)"
                      :key="deck.id"
                      :value="deck.id"
                    >
                      {{ deck.name }}
                    </option>
                  </select>
                </label>
                <label class="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                  <input v-model="saveFavoriteDeck" type="checkbox" />
                  Save as {{ selectedCharacter?.sheet.name || 'opponent' }}&rsquo;s favourite deck
                </label>
              </div>

              <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <label class="space-y-1 text-xs">
                  <span class="font-semibold text-slate-300">AI skill</span>
                  <select
                    v-model="skill"
                    class="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                  >
                    <option value="novice">Novice</option>
                    <option value="adept">Adept</option>
                    <option value="master">Master</option>
                  </select>
                </label>
                <label class="space-y-1 text-xs">
                  <span class="font-semibold text-slate-300">Play style</span>
                  <select
                    v-model="style"
                    class="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                  >
                    <option value="aggressive">Aggressive</option>
                    <option value="cautious">Cautious</option>
                    <option value="playful">Playful</option>
                  </select>
                </label>
              </div>

              <div class="space-y-1">
                <label class="inline-flex items-center gap-2 text-xs text-slate-200 cursor-pointer">
                  <input
                    :checked="autoTts"
                    type="checkbox"
                    @change="setAutoTts(($event.target as HTMLInputElement).checked)"
                  />
                  <span>Auto-TTS: speak opponent remarks aloud (with emotion tags)</span>
                </label>
                <p v-if="!configState.isTtsEnabled" class="text-[11px] text-slate-400 pl-5">
                  Speech (TTS) is currently disabled in Admin console &rarr; Speech.
                </p>
              </div>

              <div class="flex items-center justify-between pt-2">
                <div class="text-xs text-slate-400">
                  <span v-if="opponentStats">
                    Record vs {{ selectedCharacter?.sheet.name }}:
                    <strong class="text-emerald-300">{{ opponentStats.wins }}W</strong> /
                    <strong class="text-rose-300">{{ opponentStats.losses }}L</strong>
                  </span>
                </div>
                <button
                  type="button"
                  class="inline-flex items-center gap-2 rounded-md bg-amber-500 px-5 py-2.5 text-sm font-bold text-slate-950 hover:bg-amber-400 disabled:opacity-40"
                  :disabled="busy || !playerDeckId || !playerCharacterId || !opponentCharacterId"
                  @click="startDuel"
                >
                  <Play class="w-4 h-4" /> Start duel
                </button>
              </div>
            </div>

            <div class="lg:col-span-4 rounded-xl border border-white/10 bg-slate-900/70 p-4 space-y-3">
              <div class="text-xs font-bold uppercase text-slate-400">Portal record</div>
              <div class="grid grid-cols-2 gap-2 text-center">
                <div class="rounded-lg bg-emerald-500/10 border border-emerald-400/20 p-3">
                  <div class="text-2xl font-bold text-emerald-300">
                    {{ duelsData?.stats.total_wins || 0 }}
                  </div>
                  <div class="text-xs text-slate-400">Wins</div>
                </div>
                <div class="rounded-lg bg-rose-500/10 border border-rose-400/20 p-3">
                  <div class="text-2xl font-bold text-rose-300">
                    {{ duelsData?.stats.total_losses || 0 }}
                  </div>
                  <div class="text-xs text-slate-400">Losses</div>
                </div>
              </div>
              <div v-if="duelsData?.recent_duels.length" class="space-y-1.5 pt-2">
                <div class="text-xs font-semibold text-slate-400">Recent duels</div>
                <div
                  v-for="r in duelsData.recent_duels.slice(0, 6)"
                  :key="r.id"
                  class="flex items-center justify-between text-xs rounded-md bg-white/5 px-2.5 py-1.5"
                >
                  <span class="truncate text-slate-200">vs {{ r.opponent_name }}</span>
                  <span
                    class="font-bold uppercase shrink-0 ml-2"
                    :class="r.status === 'won' ? 'text-emerald-300' : 'text-rose-300'"
                  >
                    {{ r.status }}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </template>
      </div>
    </div>
  </Teleport>
</template>
