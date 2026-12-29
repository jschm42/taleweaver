import test from 'node:test'
import assert from 'node:assert/strict'

import { minutesUntil, restCommand, restEnd, restLabel, restPresets, restScale } from '../src/utils/restTime.ts'
import { isHiddenPlayerMessage } from '../src/composables/silentCommands.ts'

const EVENING = { isUnits: false, minute: 21 * 60 + 30 }

test('presets reach the next morning and nightfall', () => {
  const amounts = Object.fromEntries(restPresets(EVENING).map((p) => [p.id, p.amount]))
  assert.deepEqual(amounts, { h1: 60, h4: 240, h8: 480, morning: 570, nightfall: 1350 })
})

test('presets follow the times of day of the adventure', () => {
  const [morning] = restPresets({ ...EVENING, dayPhases: { day: '08:00' } }).filter((p) => p.id === 'morning')
  assert.equal(morning.until, '08:00')
  assert.equal(morning.amount, 630)
})

test('a time that is now means tomorrow', () => {
  assert.equal(minutesUntil(420, '07:00'), 1440)
})

test('time units have no morning and count whole units', () => {
  const presets = restPresets({ isUnits: true, minute: null }, 'Hourglasses')
  assert.deepEqual(presets.map((p) => p.label), ['1 Hourglasses', '4 Hourglasses', '8 Hourglasses'])
  assert.equal(restScale(true).max, 24)
  assert.equal(restCommand(4, true), '/rest 4')
})

test('labels, end time and command', () => {
  assert.equal(restLabel(570, false), '9 h 30 min')
  assert.equal(restLabel(30, false), '30 min')
  assert.equal(restEnd(1290, 570, false), '07:00')
  assert.equal(restEnd(1290, 990, true), '02:00 PM')
  assert.equal(restCommand(90, false), '/rest 90m')
  assert.equal(restCommand(570, false, '07:00'), '/rest until 07:00')
})

test('the raw rest command is not shown in the story', () => {
  assert.equal(isHiddenPlayerMessage('/rest 90m'), true)
  assert.equal(isHiddenPlayerMessage('I rest'), false)
})
