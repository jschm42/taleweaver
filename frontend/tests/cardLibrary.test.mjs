import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const file = new URL('./__temp_cardLibrary.mjs', import.meta.url)
const source = readFileSync(new URL('../src/utils/cardLibrary.ts', import.meta.url), 'utf8')
writeFileSync(
  file,
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText,
)
after(() => unlinkSync(file))
const { defaultLibraryFilters, filterPackages, ownedText, packageLanguages, packageSummary } = await import(
  file.href
)

function card(name, kind, rarity, count = 1, base = false) {
  return { name, kind, rarity, cost: 1, count, base }
}

const deck = {
  id: 'd',
  kind: 'deck',
  title: 'Harbor Smugglers',
  teaser: 'From the fog.',
  author: 'Jane',
  language: 'en',
  variant: 'quick',
  installed: false,
  installed_version: null,
  update_available: false,
  owned_cards: 1,
  cards: [card('Ember Fox', 'FIGHTER', 'COMMON', 2, true), card('Lantern', 'SEAL', 'RARE'), card('Net', 'TRICK', 'COMMON')],
}
const pack = {
  ...deck,
  id: 'p',
  kind: 'cards',
  title: 'Nordlicht',
  language: 'de',
  variant: null,
  installed: true,
  cards: [card('Wolf', 'FIGHTER', 'RARE')],
}
const all = [deck, pack]

function found(tab, change) {
  return filterPackages(all, tab, { ...defaultLibraryFilters(), ...change }).map((item) => item.id)
}

test('each tab lists its own kind', () => {
  assert.deepEqual(found('deck', {}), ['d'])
  assert.deepEqual(found('cards', {}), ['p'])
})

test('the search covers titles, authors and card names', () => {
  assert.deepEqual(found('deck', { search: ' lantern ' }), ['d'])
  assert.deepEqual(found('deck', { search: 'jane' }), ['d'])
  assert.deepEqual(found('deck', { search: 'wolf' }), [])
})

test('kind and rarity must match on the same card', () => {
  assert.deepEqual(found('deck', { kind: 'SEAL', rarity: 'RARE' }), ['d'])
  assert.deepEqual(found('deck', { kind: 'FIGHTER', rarity: 'RARE' }), [])
})

test('the variant filter does not empty the card pack tab', () => {
  assert.deepEqual(found('deck', { variant: 'standard' }), [])
  assert.deepEqual(found('cards', { variant: 'standard' }), ['p'])
})

test('language and installed narrow the list', () => {
  assert.deepEqual(packageLanguages(all), ['de', 'en'])
  assert.deepEqual(found('cards', { language: 'en' }), [])
  assert.deepEqual(found('deck', { installedOnly: true }), [])
})

test('texts describe the package and what the player has of it', () => {
  assert.equal(packageSummary(deck), 'Quick deck, 4 cards')
  assert.equal(packageSummary(pack), '1 card')
  assert.equal(ownedText(deck), '1 of 2 cards are already yours')
  assert.equal(ownedText(pack), '')
  assert.equal(
    ownedText({ ...pack, update_available: true, installed_version: '1.0.0' }),
    'You have version 1.0.0',
  )
})
