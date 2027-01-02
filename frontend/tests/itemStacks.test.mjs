import { test } from 'node:test'
import assert from 'node:assert/strict'
import { formatStackFull, itemQuantity, stackBadge } from '../src/components/game/sheet/itemStack.ts'
import { canStack, normalizeItemStack, stackHookValues } from '../src/composables/editor/useItemStackForm.ts'
import { heldStacksPayload, stackSpots, stacksAt } from '../src/components/editor/items/heldStacks.ts'
import { PROXY_ITEMS, TW_NAMESPACES } from '../src/utils/twScriptApiDefinitions.ts'

test('stack badge and tooltip show the quantity, single items show nothing', () => {
  const coins = { stack: { quantity: 12, max: 99 } }
  assert.equal(stackBadge(coins), '×12')
  assert.equal(formatStackFull(coins), '12 / 99')
  assert.equal(formatStackFull({ stack: { quantity: 1, max: 0 } }), '1')
  assert.equal(stackBadge({ name: 'Rope' }), '')
  assert.equal(itemQuantity({ name: 'Rope' }), 1)
})

test('the editor form keeps valid places and the carry limit', () => {
  assert.equal(normalizeItemStack(null), null)
  assert.equal(normalizeItemStack({}), null)
  assert.deepEqual(
    normalizeItemStack({
      quantity: 500,
      max: 99,
      places: [{ at: ' CELLAR ', quantity: 7, hidden: true }, { at: '', quantity: 3 }, { at: 'CHEST', quantity: -2 }],
    }),
    {
      quantity: 99,
      max: 99,
      places: [
        { at: 'CELLAR', quantity: 7, hidden: true },
        { at: 'CHEST', quantity: 1, hidden: false },
      ],
    },
  )
})

test('equipment, containers and recipes cannot stack', () => {
  assert.equal(canStack('CONSUMABLE'), true)
  for (const type of ['WEAPON', 'WEARABLE', 'CONTAINER', 'SWITCH', 'CONSTRUCTABLE']) assert.equal(canStack(type), false)
})

test('trigger fields come from the item, then from its metadata', () => {
  const values = stackHookValues({ on_stack_empty_text: ' Gone. ' }, { on_stack_added_text: 'Clink.' })
  assert.equal(values.on_stack_empty_text, 'Gone.')
  assert.equal(values.on_stack_added_text, 'Clink.')
  assert.equal(values.on_stack_removed_script, '')
})

test('script autocomplete knows the quantity functions', () => {
  const names = (items) => items.map((item) => item.name)
  for (const name of ['quantity', 'add_quantity', 'remove_quantity', 'move_quantity']) {
    assert.ok(names(TW_NAMESPACES.objects.items).includes(name), `missing tw.objects.${name}`)
  }
  assert.ok(names(TW_NAMESPACES.player.items).includes('quantity'))
  for (const name of ['quantity', 'max_quantity', 'is_stackable', 'set_quantity']) {
    assert.ok(names(PROXY_ITEMS.ObjectProxy).includes(name), `missing ObjectProxy.${name}`)
  }
})

test('a scene, container or character lists the stacks it holds', () => {
  const stack = (quantity, places = []) => ({ stack: { quantity, max: 0, places } })
  const entities = [
    { id: 'COINS', item_type: 'PICKABLE', current_scene_id: 'CELL', metadata_json: stack(5, [
      { at: 'CELLAR', quantity: 7, hidden: true },
      { at: 'TRADER', quantity: 3 },
    ]) },
    { id: 'RUBY', item_type: 'PICKABLE', current_scene_id: 'CELL', metadata_json: stack(2) },
    { id: 'SWORD', item_type: 'WEAPON', current_scene_id: 'CELL', metadata_json: stack(2) },
    { id: 'CHEST', item_type: 'CONTAINER', current_scene_id: 'CELL', inventory: [{ id: 'RUBY' }] },
    { id: 'TRADER', entity_type: 'NPC', current_scene_id: 'CELLAR', inventory: [] },
  ]
  // The ruby lies in the chest, not openly in the cell
  assert.deepEqual(stacksAt('CELL', entities), [{ item_id: 'COINS', quantity: 5, hidden: false, startsHere: true }])
  assert.deepEqual(stacksAt('CHEST', entities), [{ item_id: 'RUBY', quantity: 2, hidden: false, startsHere: true }])
  assert.deepEqual(stacksAt('CELLAR', entities), [{ item_id: 'COINS', quantity: 7, hidden: true, startsHere: false }])
  assert.deepEqual(stackSpots('COINS', entities).map((spot) => `${spot.holderId} ${spot.quantity}`), ['CELL 5', 'CELLAR 7', 'TRADER 3'])
  const unfinished = { item_id: '', quantity: 1, hidden: false, startsHere: false }
  assert.deepEqual(heldStacksPayload([...stacksAt('CELLAR', entities), unfinished]), [{ item_id: 'COINS', quantity: 7, hidden: true }])
})
