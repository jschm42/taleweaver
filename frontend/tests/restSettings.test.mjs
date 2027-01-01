import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  defaultTimeSkip,
  isSkipDuration,
  isTimeSkipValid,
  readResting,
  readTimeSkip,
  restingErrors,
} from '../src/utils/restSettings.ts'

test('durations are read like the engine reads them', () => {
  for (const good of ['6h', '1h 30m', '-2h', '45 minutes', '4', 'until 07:00', 'until morning', 'back to 20:00']) {
    assert.equal(isSkipDuration(good, false), true, good)
  }
  for (const bad of ['', '0h', 'soon', 'until tea', '25:99']) assert.equal(isSkipDuration(bad, false), false, bad)
})

test('custom time units know no time of day and no days', () => {
  assert.equal(isSkipDuration('4 units', true), true)
  assert.equal(isSkipDuration('until morning', true), false)
  assert.equal(isSkipDuration('2d', true), false)
})

test('resting is on and without limits until the author changes it', () => {
  const resting = readResting(undefined)
  assert.equal(resting.enabled, true)
  assert.equal(resting.command_enabled, true)
  assert.equal(resting.effects.hp_per_hour, 0)
  assert.deepEqual(restingErrors(undefined), {})
  assert.deepEqual(Object.keys(restingErrors({ max_duration: 'long' })), ['rest_max'])
})

test('a time skip item must offer something readable', () => {
  assert.equal(isTimeSkipValid(defaultTimeSkip(false), false), true)
  assert.equal(isTimeSkipValid(defaultTimeSkip(true), true), true)
  assert.equal(isTimeSkipValid({ options: [] }, false), false)
  assert.equal(isTimeSkipValid({ free_choice: true, min_duration: '-4h', max_duration: '8h' }, false), true)
  assert.equal(isTimeSkipValid({ free_choice: true, min_duration: 'x', max_duration: '8h' }, false), false)
  assert.equal(readTimeSkip({ options: [{ label: 'Nap', duration: '1h' }] }).effects, null)
})
