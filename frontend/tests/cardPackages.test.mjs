import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const file = new URL('./__temp_cardPackages.mjs', import.meta.url)
const source = readFileSync(new URL('../src/utils/cardPackages.ts', import.meta.url), 'utf8')
writeFileSync(
  file,
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText,
)
after(() => unlinkSync(file))
const { changesCollection, initialDecisions, restrictedCards, resultText } = await import(file.href)

const plan = {
  cards: [
    { card_id: 'A', status: 'same', options: ['keep'], default: 'keep' },
    { card_id: 'B', status: 'conflict', options: ['keep', 'copy'], default: 'keep' },
  ],
  deck: { status: 'same', options: ['keep'], default: 'keep' },
  core_cards: [{ card_id: 'C', takes_picture: false }],
}

test('only items with a choice get a decision', () => {
  assert.deepEqual(initialDecisions(plan), { cards: { B: 'keep' }, deck: null })
})

test('an import that keeps everything changes nothing', () => {
  const start = initialDecisions(plan)
  assert.equal(changesCollection(plan, start), false)
  assert.equal(changesCollection(plan, { ...start, cards: { B: 'copy' } }), true)
  const added = { ...plan, deck: { status: 'new', options: ['add'], default: 'add' } }
  assert.equal(changesCollection(added, start), true)
  const pictures = { ...plan, core_cards: [{ card_id: 'C', takes_picture: true }] }
  assert.equal(changesCollection(pictures, start), true)
})

test('the result names what happened', () => {
  const result = { added: 1, updated: 2, kept: 3, deck_id: 'd', deck_action: 'add' }
  assert.equal(resultText(result), 'Import finished: 1 card added, 2 cards updated, deck added.')
  assert.equal(resultText({ added: 0, updated: 0, pictures: 2, deck_action: 'keep' }), 'Import finished: 2 pictures added.')
  assert.equal(resultText({ added: 0, updated: 0, kept: 4, deck_action: 'keep' }), 'Nothing was changed.')
})

test('cards of others without a sharing license are flagged', () => {
  const card = (id, author, license, readonly = false) => ({ id, readonly, definition: { author, license } })
  const items = [
    card('mine', 'Jane', null),
    card('free', 'Bob', 'CC BY 4.0'),
    card('closed', 'Bob', 'All rights reserved'),
    card('silent', 'Bob', ''),
    card('unknown', '', ''),
    card('base', 'Bob', '', true),
  ]
  assert.deepEqual(restrictedCards(items, ['', 'jane']).map((item) => item.id), ['closed', 'silent'])
})
