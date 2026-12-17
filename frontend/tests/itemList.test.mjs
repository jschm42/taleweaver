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
const { itemTypeOptions, matchesItem } = await import(tempFile.href)

const sword = { id: 'ITEM_42', name: 'Rusty Sword', item_type: 'WEAPON' }
const note = { id: 'BENCH_NOTE', name: 'Bench Note', item_type: 'READABLE' }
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
