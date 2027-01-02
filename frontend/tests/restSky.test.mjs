import { test } from 'node:test'
import assert from 'node:assert/strict'
import { lightAt, minuteAt, phaseStarts, skyJourney, sunAngle, trailAt } from '../src/components/game/rest/restSky.ts'

const scene = (changes) => ({
  ticks: 480, duration: '8 h', start_minute: 1320, phase_starts: null, interrupted: false, item_name: null, ...changes,
})
const colors = { dawn: '#100000', day: '#200000', dusk: '#300000', night: '#400000' }
const at = (minute) => lightAt(minute, phaseStarts(null), colors)

test('the clock runs from the start of the rest to its end', () => {
  const journey = skyJourney(scene())
  assert.equal(minuteAt(journey, 0), 1320)
  assert.equal(minuteAt(journey, 1), 360)
})

test('an hourglass runs backwards past midnight', () => {
  const journey = skyJourney(scene({ ticks: -120, start_minute: 60 }))
  assert.equal(minuteAt(journey, 1), 1380)
  assert.ok(minuteAt(journey, 0.9) > 1380)
})

test('a week turns the sky once and still ends at the right time', () => {
  const journey = skyJourney(scene({ ticks: 7 * 1440 + 30, start_minute: 600 }))
  assert.equal(journey.minutes, 1440 + 30)
  assert.equal(minuteAt(journey, 1), 630)
})

test('without a time of day an evening turns into a morning', () => {
  const ahead = skyJourney(scene({ start_minute: null }))
  const back = skyJourney(scene({ start_minute: null, ticks: -60 }))
  assert.equal(minuteAt(ahead, 1), minuteAt(back, 0))
  assert.equal(minuteAt(ahead, 0), minuteAt(back, 1))
})

test('the sun stands at the top of the dial at noon and the moon at midnight', () => {
  assert.equal(sunAngle(12 * 60), 0)
  assert.equal(sunAngle(0), 180)
  assert.equal(sunAngle(18 * 60), 90)
})

test('the trail follows the moon at night, runs backwards and never laps itself', () => {
  assert.deepEqual(trailAt(skyJourney(scene()), 1), { from: 330, length: 120 })
  assert.deepEqual(trailAt(skyJourney(scene({ ticks: -120, start_minute: 720 })), 1), { from: -30, length: 30 })
  assert.equal(trailAt(skyJourney(scene({ ticks: 5 * 1440 })), 1).length, 360)
})

test('the light follows the parts of the day', () => {
  assert.equal(at(12 * 60), 'rgb(32, 0, 0)')
  assert.equal(at(60), 'rgb(64, 0, 0)')
  for (let minute = 0; minute < 1440; minute += 7) assert.match(at(minute), /^rgb\(\d+, 0, 0\)$/)
})
