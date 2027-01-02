import { test } from 'node:test'
import assert from 'node:assert/strict'
import { minuteAt, phaseStarts, skyAt, skyJourney } from '../src/components/game/rest/restSky.ts'

const scene = (changes) => ({
  ticks: 480, duration: '8 h', start_minute: 1320, phase_starts: null, interrupted: false, item_name: null, ...changes,
})
const colors = Object.fromEntries(
  ['dawn', 'day', 'dusk', 'night'].map((phase, i) => [phase, [[i * 10, 0, 0], [0, i * 10, 0]]]),
)
const at = (minute) => skyAt(minute, phaseStarts(null), colors)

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

test('sun and moon take turns', () => {
  assert.equal(at(12 * 60).night, 0)
  assert.equal(at(12 * 60).moon, null)
  assert.ok(at(12 * 60).sun > 0.4)
  assert.equal(at(60).night, 1)
  assert.equal(at(60).sun, null)
  assert.ok(at(60).moon > 0.5)
  for (let minute = 0; minute < 1440; minute += 7) {
    const sky = at(minute)
    assert.ok(sky.sun !== null || sky.moon !== null, `empty sky at ${minute}`)
    assert.ok(sky.night >= 0 && sky.night <= 1 && sky.top.every(Number.isFinite))
  }
})
