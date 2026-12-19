import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const file = new URL('./__temp_deckCover.mjs', import.meta.url)
const source = readFileSync(new URL('../src/utils/deckCover.ts', import.meta.url), 'utf8')
writeFileSync(
  file,
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText,
)
after(() => unlinkSync(file))
const { coverCards, coverUrl, validCoverChoice } = await import(file.href)

const catalog = [
  { id: 'A', definition: { name: 'Plain', image_url: null } },
  { id: 'B', definition: { name: 'Fox', image_url: '/data/b.png' } },
  { id: 'C', definition: { name: 'Owl', image_url: '/data/c.png' } },
]
const entries = ['A', 'B', 'C'].map((card_id) => ({ card_id, count: 1 }))
const auto = { source: 'auto', card_id: null, draft_url: null }
const owl = { source: 'card', card_id: 'C', draft_url: null }

test('only illustrated deck cards can be the cover', () => {
  assert.deepEqual(coverCards(entries, catalog).map((card) => card.id), ['B', 'C'])
  assert.deepEqual(coverCards(entries.slice(0, 1), catalog), [])
})

test('the shown cover follows the choice', () => {
  const cards = coverCards(entries, catalog)
  assert.equal(coverUrl(auto, null, cards), '/data/b.png')
  assert.equal(coverUrl(owl, '/data/own.webp', cards), '/data/c.png')
  const own = { source: 'image', card_id: null, draft_url: null }
  assert.equal(coverUrl(own, '/data/own.webp', cards), '/data/own.webp')
  assert.equal(coverUrl({ ...own, draft_url: '/data/d.webp' }, '/data/own.webp', cards), '/data/d.webp')
  assert.equal(coverUrl(auto, null, []), null)
})

test('a cover card taken out of the deck falls back to automatic', () => {
  assert.deepEqual(validCoverChoice(owl, entries), owl)
  assert.deepEqual(validCoverChoice(owl, entries.slice(0, 2)), auto)
})
