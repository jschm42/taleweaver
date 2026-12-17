import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/components/editor/items/itemHolders.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_itemHolders.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })
const { collectItemHolders, holderNames, holdersLosingItem, LIBRARY_KIT_HOLDER } = await import(tempFile.href)

const holders = collectItemHolders({
  entities: [
    { id: 'MARA', name: 'Mara', entity_type: 'NPC', inventory: ['SWORD', { id: 'GEM' }] },
    { id: 'CHEST', name: 'Chest', entity_type: 'OBJECT', item_type: 'CONTAINER', inventory: ['COIN'] },
    { id: 'ROCK', name: 'Rock', entity_type: 'OBJECT', item_type: 'DEFAULT', inventory: ['STALE'] },
  ],
  characters: [
    { id: 'ANNA', name: 'Anna', starting_inventory: ['ROPE', ''], starting_equipment: { MainHand: 'ROPE' } },
    { id: 'BEN', name: 'Ben', starting_inventory: ['ROPE'], starting_equipment: {} },
  ],
  libraryKit: { inventory: [], equipment: { Head: 'CAP' } },
})

test('every holder is found, each once per item', () => {
  assert.equal(holderNames(holders.get('SWORD')), 'Mara')
  assert.equal(holderNames(holders.get('GEM')), 'Mara')
  assert.equal(holderNames(holders.get('COIN')), 'Chest')
  assert.equal(holderNames(holders.get('ROPE')), 'Anna, Ben')
  assert.deepEqual(holders.get('CAP'), [LIBRARY_KIT_HOLDER])
  assert.equal(holders.has('STALE'), false)
  assert.equal(holders.has(''), false)
})

test('an NPC or container takes the item from everybody else', () => {
  const tom = { kind: 'npc', id: 'TOM', name: 'Tom' }
  assert.equal(holderNames(holdersLosingItem(holders.get('SWORD'), tom)), 'Mara')
  assert.equal(holderNames(holdersLosingItem(holders.get('ROPE'), tom)), 'Anna, Ben')
  assert.deepEqual(holdersLosingItem(holders.get('SWORD'), holders.get('SWORD')[0]), [])
})

test('playable characters share items but take them from NPCs', () => {
  const ben = { kind: 'character', id: 'BEN', name: 'Ben' }
  assert.deepEqual(holdersLosingItem(holders.get('ROPE'), ben), [])
  assert.deepEqual(holdersLosingItem(holders.get('ROPE'), LIBRARY_KIT_HOLDER), [])
  assert.equal(holderNames(holdersLosingItem(holders.get('SWORD'), ben)), 'Mara')
})
