import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const file = new URL('./__temp_verticalSwipe.mjs', import.meta.url)
const source = readFileSync(new URL('../src/composables/useVerticalSwipe.ts', import.meta.url), 'utf8')
writeFileSync(
  file,
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText,
)
after(() => unlinkSync(file))
const { useVerticalSwipe } = await import(file.href)

/** Moves a pointer from 100/100 to the given point and returns the swipes it triggered. */
function swipesOf(x, y, { pointerType = 'touch', inPopup = false } = {}) {
  const swipes = []
  const swipe = useVerticalSwipe({ onUp: () => swipes.push('up'), onDown: () => swipes.push('down'), ignore: '.popup' })
  const event = { pointerId: 1, isPrimary: true, pointerType, target: { closest: () => (inPopup ? {} : null) } }
  swipe.pointerdown({ ...event, clientX: 100, clientY: 100 })
  swipe.pointermove({ ...event, clientX: x, clientY: y })
  swipe.pointermove({ ...event, clientX: x, clientY: y })
  return swipes
}

test('a vertical finger move is one swipe', () => {
  assert.deepEqual(swipesOf(105, 140), ['down'])
  assert.deepEqual(swipesOf(95, 60), ['up'])
})

test('taps, sideways moves, the mouse and popups are left alone', () => {
  assert.deepEqual(swipesOf(102, 108), [])
  assert.deepEqual(swipesOf(160, 130), [])
  assert.deepEqual(swipesOf(100, 160, { pointerType: 'mouse' }), [])
  assert.deepEqual(swipesOf(100, 160, { inPopup: true }), [])
})
