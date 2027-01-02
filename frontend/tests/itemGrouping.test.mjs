import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

function transpile(relPath) {
  const source = readFileSync(new URL(relPath, import.meta.url), 'utf8')
  return ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
}

const tempFiles = []
function writeTemp(name, content) {
  const file = new URL(`./${name}`, import.meta.url)
  writeFileSync(file, content)
  tempFiles.push(file)
  return file
}

after(() => {
  for (const file of tempFiles) {
    try {
      unlinkSync(file)
    } catch {
      /* best-effort cleanup */
    }
  }
})

// itemGrouping.ts imports ./itemResource; stub both into temp files with rewritten import
const resourceSrc = transpile('../src/components/game/sheet/itemResource.ts')
writeTemp('__temp_itemResource_for_grouping.mjs', resourceSrc)
const groupingSrc = transpile('../src/components/game/sheet/itemGrouping.ts').replace(
  './itemResource',
  './__temp_itemResource_for_grouping.mjs',
).replace('./itemStack', '../src/components/game/sheet/itemStack.ts')
const groupingFile = writeTemp('__temp_itemGrouping.mjs', groupingSrc)

const { groupEntries, groupInventoryItems, groupLimit, groupReferences, itemOriginId } = await import(groupingFile.href)

test('itemOriginId prefers cloned_from over id and normalizes case', () => {
  assert.equal(itemOriginId({ id: 'potion_2', cloned_from: 'potion' }), 'POTION')
  assert.equal(itemOriginId({ id: 'torch_1' }), 'TORCH_1')
  assert.equal(itemOriginId(null), '')
})

test('groupInventoryItems groups identical clones and splits differing states/resources/origins', () => {
  const items = [
    { id: 'POTION', name: 'Healing Potion', item_type: 'CONSUMABLE', resource: { label: 'Sips', current: 2, max: 2 } },
    { id: 'POTION_1', cloned_from: 'POTION', name: 'Healing Potion', item_type: 'CONSUMABLE', resource: { label: 'Sips', current: 2, max: 2 } },
    { id: 'POTION_2', cloned_from: 'POTION', name: 'Healing Potion', item_type: 'CONSUMABLE', resource: { label: 'Sips', current: 1, max: 2 } },
    { id: 'OTHER_POTION', name: 'Healing Potion', item_type: 'CONSUMABLE', resource: { label: 'Sips', current: 2, max: 2 } },
    { id: 'LAMP', name: 'Lamp', item_type: 'TOOL', switch_state: 'OFF' },
    { id: 'LAMP_1', cloned_from: 'LAMP', name: 'Lamp', item_type: 'TOOL', switch_state: 'ON' },
    { id: 'LAMP_2', cloned_from: 'LAMP', name: 'Lamp', item_type: 'TOOL', switch_state: 'OFF' },
    { id: 'RING', name: 'Gold Ring', item_type: 'WEARABLE', equipped_slot: 'Ring_1' },
    { id: 'RING_1', cloned_from: 'RING', name: 'Gold Ring', item_type: 'WEARABLE' },
  ]

  const groups = groupInventoryItems(items)
  assert.equal(groups.length, 7)

  assert.equal(groups[0].count, 2)
  assert.deepEqual(groups[0].items.map((i) => i.id), ['POTION', 'POTION_1'])

  assert.equal(groups[1].count, 1)
  assert.equal(groups[1].item.id, 'POTION_2')

  assert.equal(groups[2].count, 1)
  assert.equal(groups[2].item.id, 'OTHER_POTION')

  assert.equal(groups[3].count, 2)
  assert.deepEqual(groups[3].items.map((i) => i.id), ['LAMP', 'LAMP_2'])

  assert.equal(groups[4].count, 1)
  assert.equal(groups[4].item.id, 'LAMP_1')

  assert.equal(groups[5].count, 1)
  assert.equal(groups[6].count, 1)
})

test('a stack is one group that counts its quantity and is named with an amount', () => {
  const [coins, rope, twins] = groupInventoryItems([
    { id: 'COINS', name: 'Coin', stack: { quantity: 12, max: 99, base_id: 'COINS' } },
    { id: 'ROPE', name: 'Rope' },
    { id: 'KEY', name: 'Key' },
    { id: 'KEY_1', cloned_from: 'KEY', name: 'Key' },
  ])
  assert.equal(coins.count, 12)
  assert.deepEqual(groupReferences(coins, 5), ['COINS*5'])
  assert.deepEqual(groupReferences(coins, 0), [])
  assert.deepEqual(groupReferences(rope, 1), ['ROPE'])
  assert.deepEqual(groupReferences(twins, 2), ['KEY', 'KEY_1'])

  // In a container a stack takes up one place, copies take up one each.
  assert.equal(groupEntries(coins, 7), 1)
  assert.equal(groupEntries(twins, 2), 2)
  assert.equal(groupLimit(coins, 1), 12)
  assert.equal(groupLimit(coins, 0), 0)
  assert.equal(groupLimit(twins, 1), 1)
})
