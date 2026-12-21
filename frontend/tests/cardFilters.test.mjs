import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/utils/cardFilters.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_cardFilters.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })
const { defaultCardFilters, filterAndSortCards, hasDieCondition } = await import(tempFile.href)

const cards = [
  {
    id: 'SOOT_FOX',
    definition: {
      id: 'SOOT_FOX',
      set_id: 'CORE',
      name: 'Soot Fox',
      kind: 'FIGHTER',
      cost: 3,
      might: 2,
      endurance: 3,
      keywords: ['SWIFT'],
      abilities: [{ trigger: 'ON_DIE_ASSIGNED', die_min: 5, effect: 'DAMAGE', target: 'ENEMY_FIGHTER', amount: 2 }],
      rules_text: 'Swift. With a die of 5 or more: deal 2 damage.',
      flavor: 'Smells of smoke.',
      rarity: 'UNCOMMON',
      origin: 'base',
    },
    budget: { used: 8, budget: 12, margin: 4, power: 94, rating: 'FAIR' },
    used_in_decks: [{ id: 'd1', name: 'Ember' }],
    readonly: true,
  },
  {
    id: 'STAR_SEER',
    definition: {
      id: 'STAR_SEER',
      set_id: 'CORE',
      name: 'Star Seer',
      kind: 'FIGHTER',
      cost: 3,
      might: 1,
      endurance: 4,
      keywords: ['TOUGH:1'],
      abilities: [{ trigger: 'ON_STAR_ROLLED', effect: 'DRAW', target: 'SELF', amount: 1 }],
      rules_text: 'Tough 1. When a star is rolled: draw 1 card.',
      flavor: 'Reads bone and brass.',
      rarity: 'RARE',
      origin: 'base',
    },
    budget: { used: 9, budget: 12, margin: 3, power: 106, rating: 'FAIR' },
    used_in_decks: [],
    readonly: true,
  },
  {
    id: 'PAIR_GAMBIT',
    definition: {
      id: 'PAIR_GAMBIT',
      set_id: 'CUSTOM',
      name: 'Pair Gambit',
      kind: 'TRICK',
      cost: 2,
      might: 0,
      endurance: 0,
      keywords: [],
      abilities: [{ trigger: 'ON_PLAY', pair: true, effect: 'DRAW', target: 'SELF', amount: 2 }],
      rules_text: 'If you have a pair: draw 2 cards.',
      flavor: 'Double pips.',
      rarity: 'RARE',
      origin: 'own',
    },
    budget: { used: 6, budget: 9, margin: 3, power: 80, rating: 'FAIR' },
    used_in_decks: [],
    readonly: false,
  },
]

test('search matches name and rules text ignoring case', () => {
  const f = { ...defaultCardFilters(), search: 'star is rolled' }
  assert.deepEqual(filterAndSortCards(cards, f).map((c) => c.id), ['STAR_SEER'])
})

test('keyword filter strips valued suffixes like TOUGH:1', () => {
  const f = { ...defaultCardFilters(), keyword: 'TOUGH' }
  assert.deepEqual(filterAndSortCards(cards, f).map((c) => c.id), ['STAR_SEER'])
})

test('die condition and usage filters narrow cards accurately', () => {
  assert.equal(hasDieCondition(cards[0], 'die_min'), true)
  assert.equal(hasDieCondition(cards[1], 'star'), true)
  assert.equal(hasDieCondition(cards[2], 'pair'), true)

  const usedOnly = { ...defaultCardFilters(), usage: 'in_deck' }
  assert.deepEqual(filterAndSortCards(cards, usedOnly).map((c) => c.id), ['SOOT_FOX'])

  const unusedOnly = { ...defaultCardFilters(), usage: 'unused', origin: 'own' }
  assert.deepEqual(filterAndSortCards(cards, unusedOnly).map((c) => c.id), ['PAIR_GAMBIT'])
})

test('sorting by cost and name works ascending and descending', () => {
  assert.deepEqual(
    filterAndSortCards(cards, defaultCardFilters(), 'cost', 'asc').map((c) => c.id),
    ['PAIR_GAMBIT', 'SOOT_FOX', 'STAR_SEER'],
  )
  assert.deepEqual(
    filterAndSortCards(cards, defaultCardFilters(), 'name', 'desc').map((c) => c.id),
    ['STAR_SEER', 'SOOT_FOX', 'PAIR_GAMBIT'],
  )
})
