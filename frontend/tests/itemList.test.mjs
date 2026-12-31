import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/components/editor/items/itemList.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_itemList.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })
const { cleanItemTags, collectItemTags, itemTagOptions, itemTagsOf, itemTypeOptions, matchesItem } = await import(tempFile.href)

const sword = { id: 'ITEM_42', name: 'Rusty Sword', item_type: 'WEAPON', tags: ['weapon', 'metal'] }
const note = { id: 'BENCH_NOTE', name: 'Bench Note', item_type: 'READABLE', metadata_json: { tags: ['clue', 'paper'] } }
const rock = { id: 'ROCK', name: null, item_type: null }

test('the search matches ID, name and type, every word, ignoring case', () => {
  assert.equal(matchesItem(sword, 'item_4', ''), true)
  assert.equal(matchesItem(sword, 'sword RUSTY', ''), true)
  assert.equal(matchesItem(sword, 'weapon', ''), true)
  assert.equal(matchesItem(note, 'text log', ''), true)
  assert.equal(matchesItem(sword, 'rusty note', ''), false)
  assert.equal(matchesItem(rock, '', ''), true)
})

test('the type filter combines with the search; no type counts as default', () => {
  assert.equal(matchesItem(sword, 'rusty', 'WEAPON'), true)
  assert.equal(matchesItem(sword, 'rusty', 'READABLE'), false)
  assert.equal(matchesItem(rock, '', 'DEFAULT'), true)
})

test('only existing types are offered, with counts', () => {
  assert.deepEqual(itemTypeOptions([sword, note, rock, sword]), [
    { value: '', label: 'All types' },
    { value: 'DEFAULT', label: 'Default (1)' },
    { value: 'READABLE', label: 'Text log (1)' },
    { value: 'WEAPON', label: 'Weapon (2)' },
  ])
})

test('item tags normalize, collect, filter and combine with search', () => {
  assert.deepEqual(cleanItemTags('Food, Stale Bread, FOOD, bad!, '), ['food', 'stale-bread'])
  assert.equal(cleanItemTags(Array.from({ length: 20 }, (_, i) => `t${i}`)).length, 12)
  assert.deepEqual(itemTagsOf(note), ['clue', 'paper'])
  assert.deepEqual(collectItemTags([sword, note, rock]), ['clue', 'metal', 'paper', 'weapon'])
  assert.deepEqual(itemTagOptions([sword, note, sword]), [
    { value: '', label: 'All tags' },
    { value: 'clue', label: '#clue (1)' },
    { value: 'metal', label: '#metal (2)' },
    { value: 'paper', label: '#paper (1)' },
    { value: 'weapon', label: '#weapon (2)' },
  ])
  assert.equal(matchesItem(sword, 'metal', 'WEAPON', 'weapon'), true)
  assert.equal(matchesItem(sword, '', 'WEAPON', 'clue'), false)
  assert.equal(matchesItem(note, 'paper', '', 'clue'), true)
})
