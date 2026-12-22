<script setup lang="ts">
import { computed, ref } from 'vue'
import { Play } from 'lucide-vue-next'
import DuelDicePicker from '@/components/portal/cards/DuelDicePicker.vue'
import DuelSpeechOptions from '@/components/portal/cards/DuelSpeechOptions.vue'
import type { DuelArenas } from '@/composables/useDuelArenas'
import type { DuelLobby } from '@/composables/useDuelLobby'
import type { DuelPreferences } from '@/composables/useDuelPreferences'
import type { AiSkill, AiStyle, MatchFormat, RulesVariant, UserDeckRecord } from '@/types/cards'
import { formatAgeRating } from '@/utils/contentRating'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'
import DuelArenaPicker from './DuelArenaPicker.vue'
import DuelChoice from './DuelChoice.vue'
import DuelContestantTile from './DuelContestantTile.vue'
import DuelPickerModal, { type DuelPickerItem } from './DuelPickerModal.vue'

/** Everything the player decides before a duel: who, with which deck, how and where. */
const props = defineProps<{
  lobby: DuelLobby
  arenas: DuelArenas
  preferences: DuelPreferences
  busy: boolean
}>()
const emit = defineEmits<{ start: [] }>()

type Picker = 'playerCharacter' | 'playerDeck' | 'opponentCharacter' | 'opponentDeck'

const {
  setup,
  characters,
  defaultCharacters,
  decks,
  player,
  opponent,
  playerDeck,
  opponentDeck,
  record,
  formatProblem,
  ready,
  duels,
} = props.lobby
const { autoTts, fighterRemarks, inCharacter, fighterTts, dice } = props.preferences

const VARIANTS: { value: RulesVariant; label: string; hint: string }[] = [
  { value: 'quick', label: 'Quick', hint: '15 cards, 12 Vitality' },
  { value: 'standard', label: 'Standard', hint: '30 cards, 20 Vitality' },
]
const SKILLS: { value: AiSkill; label: string; hint: string }[] = [
  { value: 'novice', label: 'Novice', hint: 'Makes mistakes' },
  { value: 'adept', label: 'Adept', hint: 'Plays solid turns' },
  { value: 'master', label: 'Master', hint: 'Looks for the best move' },
]
const STYLES: { value: AiStyle; label: string; hint: string }[] = [
  { value: 'aggressive', label: 'Bold', hint: 'Goes for your Vitality' },
  { value: 'cautious', label: 'Careful', hint: 'Protects its own side first' },
  { value: 'playful', label: 'Playful', hint: 'Likes surprising moves' },
]
const PICKER_TITLES: Record<Picker, string> = {
  playerCharacter: 'Choose your character',
  playerDeck: 'Choose your deck',
  opponentCharacter: 'Choose your opponent',
  opponentDeck: "Choose your opponent's deck",
}

const formats = computed<{ value: MatchFormat['id']; label: string; hint: string }[]>(() =>
  (duels.value?.match_formats ?? []).map(({ id, name, hint }) => ({ value: id, label: name, hint })),
)

const picker = ref<Picker>('playerCharacter')
const pickerOpen = ref(false)
const isDeckPicker = computed(() => picker.value === 'playerDeck' || picker.value === 'opponentDeck')

function openPicker(which: Picker): void {
  picker.value = which
  pickerOpen.value = true
}

function deckBadge(deck: UserDeckRecord): string | undefined {
  if (picker.value === 'opponentDeck' && deck.id === opponent.value?.favorite_deck_id) return 'Favourite'
  return deck.is_starter ? 'Starter' : undefined
}

const characterItems = computed<DuelPickerItem[]>(() => {
  const own = characters.value.map(({ id, sheet }) => ({
    id,
    title: sheet.name || 'Unnamed',
    subtitle: sheet.role,
    image:
      sheet.profile_image && hasRenderableImagePath(sheet.profile_image)
        ? getImageUrl(sheet.profile_image)
        : null,
  }))
  const ownNames = new Set(characters.value.map(({ sheet }) => (sheet.name || '').trim().toLowerCase()))
  const defaults = defaultCharacters.value
    .filter((entry) => !ownNames.has(entry.name.trim().toLowerCase()))
    .map((entry) => ({
      id: `default:${entry.key}`,
      title: entry.name,
      subtitle: entry.role,
      image: entry.image_url,
      badge: 'Default',
    }))
  return [...own, ...defaults]
})
const deckItems = computed<DuelPickerItem[]>(() =>
  decks.value.map((deck) => ({
    id: deck.id,
    title: deck.name,
    subtitle: deck.description,
    image: getImageUrl(deck.cover.image_url),
    badge: [
      deckBadge(deck),
      deck.age_rating != null ? formatAgeRating(deck.age_rating) : '',
      `Power ${deck.validation.power}`,
    ]
      .filter(Boolean)
      .join(' · '),
  })),
)
const pickerItems = computed<DuelPickerItem[]>(() => {
  if (!isDeckPicker.value) return characterItems.value
  if (picker.value === 'playerDeck') return deckItems.value
  const random = { id: '', title: 'Random starter deck', subtitle: 'You find out during the duel.' }
  return [random, ...deckItems.value]
})
const pickerSelection = computed(
  () =>
    ({
      playerCharacter: setup.playerCharacterId,
      playerDeck: setup.playerDeckId,
      opponentCharacter: setup.opponentCharacterId,
      opponentDeck: opponentDeck.value?.id ?? '',
    })[picker.value],
)

async function onPick(id: string): Promise<void> {
  if (id.startsWith('default:')) {
    const created = await props.lobby.importDefaultCharacter(id.slice('default:'.length))
    if (!created) return
    id = created.id
  }
  const apply: Record<Picker, () => void> = {
    playerCharacter: () => (setup.playerCharacterId = id),
    playerDeck: () => (setup.playerDeckId = id),
    opponentCharacter: () => (setup.opponentCharacterId = id),
    opponentDeck: () => props.lobby.chooseOpponentDeck(id || null),
  }
  apply[picker.value]()
}

const recordNote = computed(() =>
  record.value ? `Your record: ${record.value.wins} won, ${record.value.losses} lost` : '',
)
const canKeepFavorite = computed(
  () => opponentDeck.value !== null && opponentDeck.value.id !== opponent.value?.favorite_deck_id,
)
const diceSummary = computed(() => {
  const chosen = [...dice.value].sort().join()
  const set = duels.value?.dice_sets.find((entry) => [...entry.dice].sort().join() === chosen)
  return `${set?.name ?? 'Own choice'}, ${dice.value.length} dice`
})
const speechSummary = computed(() => {
  const remarks = fighterRemarks.value ? 'Fighters comment' : 'Fighters stay silent'
  return `${remarks}, speech ${autoTts.value ? 'on' : 'off'}`
})
</script>

<template>
  <div class="space-y-5">
    <div class="relative grid gap-4 md:grid-cols-2 md:gap-6">
      <DuelContestantTile
        side="player"
        :character="player"
        :deck="playerDeck"
        @pick-character="openPicker('playerCharacter')"
        @pick-deck="openPicker('playerDeck')"
      />
      <DuelContestantTile
        side="opponent"
        :character="opponent"
        :deck="opponentDeck"
        :note="recordNote"
        @pick-character="openPicker('opponentCharacter')"
        @pick-deck="openPicker('opponentDeck')"
      />
      <div
        class="pointer-events-none absolute left-1/2 top-1/2 z-10 flex h-14 w-14 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full border-2 border-amber-300 bg-slate-950 font-fantasy text-xl font-bold text-amber-200 shadow-2xl md:h-20 md:w-20 md:text-2xl"
        aria-hidden="true"
      >
        VS
      </div>
    </div>

    <label v-if="canKeepFavorite" class="flex items-center gap-2 text-sm text-slate-300 md:justify-end">
      <input v-model="setup.saveFavoriteDeck" type="checkbox" class="accent-amber-400" />
      Make this the favourite deck of {{ opponent?.sheet.name || 'your opponent' }}
    </label>

    <section class="grid gap-5 rounded-3xl border border-white/10 bg-slate-900/70 p-5 md:grid-cols-2 xl:grid-cols-4" aria-label="Rules">
      <DuelChoice v-model="setup.variant" label="Match" :options="VARIANTS" />
      <DuelChoice v-model="setup.matchFormat" label="Format" :options="formats" />
      <DuelChoice v-model="setup.skill" label="Opponent skill" :options="SKILLS" />
      <DuelChoice v-model="setup.style" label="Opponent play style" :options="STYLES" />
      <label class="flex cursor-pointer items-start gap-2 text-sm text-slate-200 md:col-span-2 xl:col-span-4">
        <input v-model="inCharacter" type="checkbox" class="mt-1 accent-amber-400" />
        <span>
          Opponent plays in character
          <span class="block text-xs text-slate-400">
            AI reads the opponent's character sheet and picks turns and remarks to match. Its turns take a few seconds longer.
          </span>
        </span>
      </label>
    </section>

    <section class="rounded-3xl border border-white/10 bg-slate-900/70 p-5" aria-label="Arena">
      <DuelArenaPicker :state="arenas" :preferences="preferences" />
    </section>

    <details class="rounded-3xl border border-white/10 bg-slate-900/70 p-5">
      <summary class="cursor-pointer text-sm font-semibold text-slate-200">
        Dice <span class="ml-2 text-xs font-normal text-slate-400">{{ diceSummary }}</span>
      </summary>
      <DuelDicePicker
        v-if="duels"
        v-model="dice"
        class="mt-4"
        :presets="duels.dice_presets"
        :sets="duels.dice_sets"
      />
    </details>
    <details class="rounded-3xl border border-white/10 bg-slate-900/70 p-5">
      <summary class="cursor-pointer text-sm font-semibold text-slate-200">
        Remarks and speech <span class="ml-2 text-xs font-normal text-slate-400">{{ speechSummary }}</span>
      </summary>
      <DuelSpeechOptions
        v-model:auto-tts="autoTts"
        v-model:fighter-remarks="fighterRemarks"
        v-model:fighter-tts="fighterTts"
        class="mt-4"
      />
    </details>

    <div
      class="sticky -bottom-2 z-20 sm:-bottom-4 lg:-bottom-8 flex items-center justify-between gap-4 rounded-2xl border border-white/10 bg-slate-950 p-3 pl-5 shadow-2xl"
    >
      <p v-if="formatProblem" class="min-w-0 text-sm text-amber-200" role="status">{{ formatProblem }}</p>
      <p v-else class="min-w-0 truncate text-sm text-slate-300">
        {{ player?.sheet.name || 'You' }} vs {{ opponent?.sheet.name || 'opponent' }}
      </p>
      <button
        type="button"
        class="inline-flex shrink-0 items-center gap-2 rounded-xl bg-amber-400 px-7 py-3 text-base font-bold text-slate-950 transition hover:bg-amber-300 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-amber-200/60 disabled:opacity-40"
        :disabled="busy || !ready"
        @click="emit('start')"
      >
        <Play class="h-5 w-5" aria-hidden="true" /> {{ busy ? 'Starting...' : 'Start duel' }}
      </button>
    </div>

    <DuelPickerModal
      v-model:open="pickerOpen"
      :title="PICKER_TITLES[picker]"
      :kind="isDeckPicker ? 'deck' : 'character'"
      :items="pickerItems"
      :selected="pickerSelection"
      @pick="onPick"
    />
  </div>
</template>
