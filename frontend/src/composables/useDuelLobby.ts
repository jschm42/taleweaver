import { computed, reactive, ref, watch, type ComputedRef, type Ref } from 'vue'
import { cardsService } from '@/services/cardsService'
import { characterLibraryService } from '@/services/characterLibraryService'
import { useToast } from '@/composables/useToast'
import type {
  AiSkill,
  AiStyle,
  CreateDuelPayload,
  DuelListResponse,
  DuelSummary,
  DuelStatsBucket,
  DuelView,
  MatchFormat,
  RulesVariant,
  UserDeckRecord,
} from '@/types/cards'
import type { DefaultCharacter, LibraryCharacter } from '@/types/heroes'

export type OpponentDeckMode = CreateDuelPayload['opponent_deck_mode']

export interface DuelSetup {
  variant: RulesVariant
  matchFormat: MatchFormat['id']
  playerCharacterId: string
  playerDeckId: string
  opponentCharacterId: string
  /** `random` draws a starter deck; every other mode plays `opponentDeckId`. */
  opponentDeckMode: OpponentDeckMode
  opponentDeckId: string
  saveFavoriteDeck: boolean
  skill: AiSkill
  style: AiStyle
}

export interface DuelLobby {
  loading: Ref<boolean>
  loaded: Ref<boolean>
  duels: Ref<DuelListResponse | null>
  characters: Ref<LibraryCharacter[]>
  defaultCharacters: Ref<DefaultCharacter[]>
  setup: DuelSetup
  /** Playable decks of the chosen variant, own ones first. */
  decks: ComputedRef<UserDeckRecord[]>
  player: ComputedRef<LibraryCharacter | null>
  opponent: ComputedRef<LibraryCharacter | null>
  playerDeck: ComputedRef<UserDeckRecord | null>
  /** Null when the opponent draws a random starter deck. */
  opponentDeck: ComputedRef<UserDeckRecord | null>
  record: ComputedRef<DuelStatsBucket | null>
  /** Why the decks may not meet in the chosen format; empty when they may. */
  formatProblem: ComputedRef<string>
  ready: ComputedRef<boolean>
  load: () => Promise<void>
  importDefaultCharacter: (key: string) => Promise<LibraryCharacter | null>
  preselectDeck: (deckId: string | undefined) => void
  chooseOpponentDeck: (deckId: string | null) => void
  payload: (dice: string[], options: DuelAiOptions) => CreateDuelPayload
}

/** The optional calls of the small model in a new duel. */
export interface DuelAiOptions {
  fighterRemarks: boolean
  inCharacter: boolean
}

/** The same duel again: both characters, decks, the arena and the opponent's skill and style stay. */
export function rematchPayload(
  duel: DuelSummary & Pick<DuelView, 'arena'>,
  dice: string[],
  options: DuelAiOptions,
): CreateDuelPayload {
  return {
    player_character_id: duel.player_character_id,
    player_deck_id: duel.player_deck_id ?? '',
    opponent_character_id: duel.opponent_character_id ?? '',
    opponent_deck_mode: 'deck',
    opponent_deck_id: duel.opponent_deck_id,
    skill: duel.opponent_skill,
    style: duel.opponent_style,
    variant: duel.variant,
    dice,
    fighter_remarks: options.fighterRemarks,
    in_character: options.inCharacter,
    arena_id: duel.arena?.id ?? null,
  }
}

/** What the Talewyrd lobby knows and what the player has chosen for the next duel. */
export function useDuelLobby(): DuelLobby {
  const toast = useToast()
  const loading = ref(false)
  const loaded = ref(false)
  const duels = ref<DuelListResponse | null>(null)
  const ownDecks = ref<UserDeckRecord[]>([])
  const starterDecks = ref<UserDeckRecord[]>([])
  const characters = ref<LibraryCharacter[]>([])
  const defaultCharacters = ref<DefaultCharacter[]>([])
  const setup = reactive<DuelSetup>({
    variant: 'quick',
    matchFormat: 'open',
    playerCharacterId: '',
    playerDeckId: '',
    opponentCharacterId: '',
    opponentDeckMode: 'random',
    opponentDeckId: '',
    saveFavoriteDeck: false,
    skill: 'adept',
    style: 'aggressive',
  })

  const decks = computed(() =>
    [...ownDecks.value.filter((deck) => deck.validation.valid), ...starterDecks.value].filter(
      (deck) => deck.variant === setup.variant,
    ),
  )
  const character = (id: string): LibraryCharacter | null =>
    characters.value.find((entry) => entry.id === id) ?? null
  const deck = (id: string): UserDeckRecord | null =>
    decks.value.find((entry) => entry.id === id) ?? null

  const player = computed(() => character(setup.playerCharacterId))
  const opponent = computed(() => character(setup.opponentCharacterId))
  const playerDeck = computed(() => deck(setup.playerDeckId))
  const opponentDeck = computed(() =>
    setup.opponentDeckMode === 'random' ? null : deck(setup.opponentDeckId),
  )
  const record = computed(() => duels.value?.stats.by_opponent[setup.opponentCharacterId] ?? null)
  const formatProblem = computed(() => {
    const maxGap = duels.value?.match_formats.find((entry) => entry.id === setup.matchFormat)?.max_power_gap
    if (maxGap == null || !playerDeck.value) return ''
    const power = playerDeck.value.validation.power
    const fits = (rival: UserDeckRecord): boolean => Math.abs(rival.validation.power - power) <= maxGap
    if (!opponentDeck.value) {
      const anyFits = starterDecks.value.some((entry) => entry.variant === setup.variant && fits(entry))
      return anyFits ? '' : `No starter deck is within ${maxGap} of your deck's power of ${power}.`
    }
    if (fits(opponentDeck.value)) return ''
    return `Power ${power} against ${opponentDeck.value.validation.power}: at most ${maxGap} apart in this format.`
  })
  const ready = computed(() =>
    Boolean(player.value && opponent.value && playerDeck.value && !formatProblem.value),
  )

  function chooseOpponentDeck(deckId: string | null): void {
    const chosen = deckId ? deck(deckId) : null
    if (!chosen) {
      setup.opponentDeckMode = 'random'
      setup.opponentDeckId = ''
      setup.saveFavoriteDeck = false
      return
    }
    const isFavorite = opponent.value?.favorite_deck_id === chosen.id
    setup.opponentDeckId = chosen.id
    setup.opponentDeckMode = isFavorite ? 'favorite' : chosen.is_starter ? 'starter' : 'deck'
    if (isFavorite) setup.saveFavoriteDeck = false
  }

  function keepValidChoices(): void {
    if (!playerDeck.value) setup.playerDeckId = decks.value[0]?.id ?? ''
    if (setup.opponentDeckMode !== 'random' && !opponentDeck.value) chooseOpponentDeck(null)
    if (!player.value) setup.playerCharacterId = characters.value[0]?.id ?? ''
    if (!opponent.value) {
      const rival = characters.value.find((entry) => entry.id !== setup.playerCharacterId)
      setup.opponentCharacterId = (rival ?? characters.value[0])?.id ?? ''
    }
  }

  watch(() => setup.variant, keepValidChoices)
  watch(
    () => setup.opponentCharacterId,
    () => chooseOpponentDeck(opponent.value?.favorite_deck_id ?? null),
  )

  function preselectDeck(deckId: string | undefined): void {
    const wanted = ownDecks.value.find((entry) => entry.id === deckId && entry.validation.valid)
    if (!wanted) return
    setup.variant = wanted.variant
    setup.playerDeckId = wanted.id
  }

  async function load(): Promise<void> {
    loading.value = true
    try {
      const [duelList, deckList, characterList, shippedChars] = await Promise.all([
        cardsService.listDuels(),
        cardsService.listDecks(),
        characterLibraryService.list(),
        characterLibraryService.listDefaults().catch(() => [] as DefaultCharacter[]),
      ])
      duels.value = duelList
      ownDecks.value = deckList.decks
      starterDecks.value = deckList.starter_decks
      characters.value = characterList
      defaultCharacters.value = shippedChars
      keepValidChoices()
      loaded.value = true
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : 'Failed to load TaleClash.')
    } finally {
      loading.value = false
    }
  }

  async function importDefaultCharacter(key: string): Promise<LibraryCharacter | null> {
    try {
      const created = await characterLibraryService.importDefault(key)
      characters.value = [...characters.value, created]
      keepValidChoices()
      toast.success(`Added "${created.sheet.name}" to your characters.`)
      return created
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : 'The character could not be added.')
      return null
    }
  }

  function payload(dice: string[], options: DuelAiOptions): CreateDuelPayload {
    const random = setup.opponentDeckMode === 'random'
    return {
      player_character_id: setup.playerCharacterId,
      player_deck_id: setup.playerDeckId,
      opponent_character_id: setup.opponentCharacterId,
      opponent_deck_mode: setup.opponentDeckMode,
      opponent_deck_id: random ? null : setup.opponentDeckId,
      save_favorite_deck: setup.saveFavoriteDeck && !random,
      skill: setup.skill,
      style: setup.style,
      variant: setup.variant,
      match_format: setup.matchFormat,
      dice,
      fighter_remarks: options.fighterRemarks,
      in_character: options.inCharacter,
    }
  }

  return {
    loading,
    loaded,
    duels,
    characters,
    defaultCharacters,
    setup,
    decks,
    player,
    opponent,
    playerDeck,
    opponentDeck,
    record,
    formatProblem,
    ready,
    load,
    importDefaultCharacter,
    preselectDeck,
    chooseOpponentDeck,
    payload,
  }
}
