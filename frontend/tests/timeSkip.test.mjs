import test from 'node:test'
import assert from 'node:assert/strict'

import { startTicks, timeSkipCommand, timeSkipLabel, timeSkipOf } from '../src/utils/timeSkip.ts'
import { allowedPresets, restEnd, restPresets, restScale } from '../src/utils/restTime.ts'
import { isHiddenPlayerMessage } from '../src/composables/silentCommands.ts'

const OPTION = { label: 'Sleep until morning', duration: 'until morning', ticks: 570 }

test('only an item with an offer opens the dialog', () => {
  assert.equal(timeSkipOf({ item_type: 'KEY' }), null)
  assert.equal(timeSkipOf({ time_skip: { options: [], free: null, unit_ticks: 60 } }), null)
  assert.ok(timeSkipOf({ time_skip: { options: [OPTION], free: null, unit_ticks: 60 } }))
})

test('labels name the direction and count units where there is no time of day', () => {
  assert.equal(timeSkipLabel(-90, 60, false), '1 h 30 min back')
  assert.equal(timeSkipLabel(0, 60, false), '0 min')
  assert.equal(timeSkipLabel(120, 60, true, 'Hourglasses'), '2 Hourglasses')
})

test('the slider starts an hour away on the steps of its range', () => {
  assert.equal(startTicks({ min: -720, max: 720, step: 60 }, 60), 60)
  assert.equal(startTicks({ min: -720, max: -120, step: 60 }, 60), -120)
  assert.equal(startTicks({ min: 120, max: 720, step: 60 }, 60), 120)
})

test('an option is sent as the author wrote it, a free choice in ticks', () => {
  assert.equal(timeSkipCommand({ id: 'BED' }, OPTION), '/time_skip BED | until morning')
  assert.equal(timeSkipCommand({ id: 'GLASS' }, -90), '/time_skip GLASS | -90t')
  assert.equal(isHiddenPlayerMessage('/time_skip BED | 6h'), true)
})

test('going back shows the earlier hour', () => {
  assert.equal(restEnd(60, -120, false), '23:00')
})

test("the Rest dialog keeps to the author's limits", () => {
  const scale = restScale(false, { min: 120, max: 300, unit_ticks: 60 })
  assert.deepEqual([scale.min, scale.max, scale.step], [120, 300, 30])
  const presets = restPresets({ isUnits: false, minute: 1290 })
  assert.deepEqual(allowedPresets(presets, scale).map((p) => p.id), ['h4'])
  assert.deepEqual(allowedPresets(presets, restScale(false, { min: 1, max: 30, unit_ticks: 60 }))[0].amount, 30)
  assert.equal(restScale(true, { min: 1, max: 480, unit_ticks: 60 }).max, 8)
  assert.equal(restScale(false, { min: 1, max: 1440, unit_ticks: 60 }).min, 30)
})
