import { test, after, beforeEach } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import { nextTick } from 'vue'
import ts from 'typescript'

const file = new URL('./__temp_duelLobby.mjs', import.meta.url)
const source = readFileSync(new URL('../src/composables/useDuelLobby.ts', import.meta.url), 'utf8').replace(
  /import \{ (cardsService|characterLibraryService|useToast) \} from .*/g,
  'const { $1 } = globalThis.lobbyStubs',
)
writeFileSync(
  file,
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText,
)
after(() => unlinkSync(file))

const deck = (id, variant, extra = {}) => ({
  id,
  name: id,
  variant,
  is_starter: false,
  validation: { valid: true, power: 100 },
  ...extra,
})
const server = {}
globalThis.lobbyStubs = {
  cardsService: {
    listDuels: async () => server.duels,
    listDecks: async () => ({ decks: server.decks, starter_decks: server.starters }),
  },
  characterLibraryService: {
    list: async () => server.characters,
    listDefaults: async () => [],
  },
  useToast: () => ({ error: (message) => server.errors.push(message) }),
}
const { rematchPayload, useDuelLobby } = await import(file.href)

beforeEach(() => {
  server.errors = []
  server.duels = {
    match_formats: [
      { id: 'open', max_power_gap: null },
      { id: 'balanced', max_power_gap: 10 },
    ],
    stats: { by_opponent: { rival: { name: 'Rival', wins: 2, losses: 1 } } },
  }
  server.decks = [deck('mine', 'quick'), deck('broken', 'quick', { validation: { valid: false } }), deck('big', 'standard')]
  server.starters = [
    deck('starter-q', 'quick', { is_starter: true }),
    deck('starter-s', 'standard', { is_starter: true }),
  ]
  server.characters = [{ id: 'hero' }, { id: 'rival' }, { id: 'fan', favorite_deck_id: 'mine' }]
})

test('two different characters and a playable deck are preselected', async () => {
  const lobby = useDuelLobby()
  await lobby.load()
  assert.equal(lobby.player.value.id, 'hero')
  assert.equal(lobby.opponent.value.id, 'rival')
  assert.deepEqual(lobby.decks.value.map((entry) => entry.id), ['mine', 'starter-q'])
  assert.equal(lobby.playerDeck.value.id, 'mine')
  assert.equal(lobby.opponentDeck.value, null)
  assert.equal(lobby.record.value.wins, 2)
  assert.ok(lobby.ready.value)
})

test('the opponent brings their favourite deck, others draw a random one', async () => {
  const lobby = useDuelLobby()
  await lobby.load()
  lobby.setup.opponentCharacterId = 'fan'
  await nextTick()
  assert.equal(lobby.payload([], {}).opponent_deck_mode, 'favorite')
  assert.equal(lobby.payload([], {}).opponent_deck_id, 'mine')
  lobby.setup.opponentCharacterId = 'rival'
  await nextTick()
  assert.equal(lobby.payload([], {}).opponent_deck_mode, 'random')
  assert.equal(lobby.payload([], {}).opponent_deck_id, null)
})

test('a chosen deck names its kind and can become the favourite', async () => {
  const lobby = useDuelLobby()
  await lobby.load()
  lobby.chooseOpponentDeck('starter-q')
  lobby.setup.saveFavoriteDeck = true
  const payload = lobby.payload(['d6'], { fighterRemarks: true, inCharacter: false })
  assert.equal(payload.opponent_deck_mode, 'starter')
  assert.equal(payload.save_favorite_deck, true)
  assert.deepEqual(payload.dice, ['d6'])
  lobby.chooseOpponentDeck(null)
  assert.equal(lobby.payload([], {}).save_favorite_deck, false)
})

test('a balanced match needs decks of similar power', async () => {
  server.decks.push(deck('monster', 'quick', { validation: { valid: true, power: 140 } }))
  const lobby = useDuelLobby()
  await lobby.load()
  lobby.chooseOpponentDeck('monster')
  assert.ok(lobby.ready.value)
  lobby.setup.matchFormat = 'balanced'
  assert.match(lobby.formatProblem.value, /100 against 140/)
  assert.equal(lobby.ready.value, false)
  lobby.chooseOpponentDeck('starter-q')
  assert.ok(lobby.ready.value)
  assert.equal(lobby.payload([], {}).match_format, 'balanced')
  lobby.setup.playerDeckId = 'monster'
  lobby.chooseOpponentDeck(null)
  assert.match(lobby.formatProblem.value, /No starter deck/)
})

test('changing the match swaps decks that no longer fit', async () => {
  const lobby = useDuelLobby()
  await lobby.load()
  lobby.chooseOpponentDeck('starter-q')
  lobby.setup.variant = 'standard'
  await nextTick()
  assert.equal(lobby.playerDeck.value.id, 'big')
  assert.equal(lobby.opponentDeck.value, null)
})

test('a deck from the library is preselected with its match, an unplayable one is ignored', async () => {
  const lobby = useDuelLobby()
  await lobby.load()
  lobby.preselectDeck('broken')
  assert.equal(lobby.setup.playerDeckId, 'mine')
  lobby.preselectDeck('big')
  await nextTick()
  assert.equal(lobby.setup.variant, 'standard')
  assert.equal(lobby.playerDeck.value.id, 'big')
})

test('a rematch repeats the duel, whatever the lobby shows', () => {
  const played = {
    variant: 'standard',
    player_character_id: 'fan',
    player_deck_id: 'big',
    opponent_character_id: 'hero',
    opponent_deck_id: 'starter-s',
    opponent_skill: 'master',
    opponent_style: 'playful',
    arena: { id: 'harbor' },
  }
  const payload = rematchPayload(played, ['d6', 'd6', 'star'], {
    fighterRemarks: true,
    inCharacter: true,
  })
  assert.equal(payload.player_character_id, 'fan')
  assert.equal(payload.opponent_character_id, 'hero')
  assert.equal(payload.opponent_deck_mode, 'deck')
  assert.equal(payload.opponent_deck_id, 'starter-s')
  assert.equal(payload.variant, 'standard')
  assert.equal(payload.skill, 'master')
  assert.equal(payload.fighter_remarks, true)
  assert.equal(payload.in_character, true)
  assert.equal(payload.arena_id, 'harbor')
  assert.equal(rematchPayload({ ...played, arena: null }, [], {}).arena_id, null)
})

test('without characters no duel can start, and a failed load is reported', async () => {
  server.characters = []
  const lobby = useDuelLobby()
  await lobby.load()
  assert.equal(lobby.ready.value, false)

  server.duels = null
  globalThis.lobbyStubs.cardsService.listDuels = async () => {
    throw new Error('offline')
  }
  const broken = useDuelLobby()
  await broken.load()
  assert.equal(broken.loaded.value, false)
  assert.deepEqual(server.errors, ['offline'])
})
