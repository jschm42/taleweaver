import assert from 'node:assert/strict'
import test from 'node:test'

import { compactOpeningView, isCompactMap, pinchOffset } from '../src/utils/mapView.ts'

const PHONE = { width: 344, height: 520 }

test('a small map opens centered and as a whole', () => {
  const view = compactOpeningView(PHONE, { width: 430, height: 120 }, { x: 135, y: 0 })
  assert.ok(Math.abs(view.zoom - 344 / 478) < 1e-9)
  assert.equal(view.offset.x, 0)
  assert.equal(view.offset.y, 0)
})

test('a single scene is not blown up', () => {
  assert.equal(compactOpeningView(PHONE, { width: 160, height: 120 }, { x: 0, y: 0 }).zoom, 0.9)
})

test('a large map opens readable around the current scene', () => {
  const map = { width: 2000, height: 1600 }
  const middle = compactOpeningView(PHONE, map, { x: 100, y: -50 })
  assert.equal(middle.zoom, 0.6)
  assert.deepEqual(middle.offset, { x: -60, y: 30 })
  const edge = compactOpeningView(PHONE, map, { x: 920, y: 0 })
  assert.equal(edge.offset.x, -(2048 * 0.6 - 344) / 2)
})

test('phones upright and sideways are compact, tablets are not', () => {
  assert.equal(isCompactMap(PHONE), true)
  assert.equal(isCompactMap({ width: 700, height: 200 }), true)
  assert.equal(isCompactMap({ width: 720, height: 1000 }), false)
})

test('pinching keeps the map point under the fingers', () => {
  const start = { zoom: 0.6, offset: { x: 20, y: -10 } }
  const from = { x: 80, y: 40 }
  const to = { x: 90, y: 30 }
  const offset = pinchOffset(start, from, to, 1.2)
  const before = (from.x - start.offset.x) / start.zoom
  const after = (to.x - offset.x) / 1.2
  assert.ok(Math.abs(before - after) < 1e-9)
})
