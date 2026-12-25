import test from 'node:test'
import assert from 'node:assert/strict'

import { dayPhasesError } from '../src/utils/dayPhases.ts'
import { isUnitsSystem, timeSettingErrors } from '../src/utils/timeSettings.ts'

test('own times of day must follow each other, but may pass midnight', () => {
  assert.equal(dayPhasesError(null), null)
  assert.equal(dayPhasesError({ dawn: '03:30', dusk: '22:00', night: '00:30' }), null)
  assert.match(dayPhasesError({ dawn: '10:00' }), /follow each other/)
  assert.match(dayPhasesError({ night: '25:00' }), /00:00 to 23:59/)
})

test('the time settings report bad times of day only for the day clock', () => {
  const time_config = { start_time: '08:00', day_phases: { dawn: '10:00' } }
  assert.ok(timeSettingErrors({ clock_enabled: true, time_system: 'relative', time_config }).day_phases)
  assert.equal(timeSettingErrors({ clock_enabled: true, time_system: 'units', time_config }).day_phases, undefined)
})

test('the editor day clock ("relative") has a time of day', () => {
  assert.equal(isUnitsSystem({ time_system: 'relative' }), false)
  assert.equal(isUnitsSystem({ time_system: 'calendar' }), false)
  assert.equal(isUnitsSystem({ time_system: 'custom_units' }), true)
})
