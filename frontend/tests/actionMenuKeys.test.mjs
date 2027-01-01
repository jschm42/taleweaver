import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const file = new URL('./__temp_actionMenuKeys.mjs', import.meta.url)
const source = readFileSync(new URL('../src/components/game/immersive/actionMenuKeys.ts', import.meta.url), 'utf8')
writeFileSync(
  file,
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText,
)
after(() => unlinkSync(file))
const { resolveActionMenuKey, slotKey } = await import(file.href)

const press = (key, extra = {}) => ({ key, altKey: false, ctrlKey: false, metaKey: false, shiftKey: false, ...extra })
const state = (extra = {}) => ({ pinned: false, hovered: false, typing: false, ...extra })

test('A toggles the bar, in a text field only with Alt', () => {
  assert.deepEqual(resolveActionMenuKey(press('a'), state()), { type: 'toggle' })
  assert.equal(resolveActionMenuKey(press('a'), state({ typing: true })), null)
  const alt = press('æ', { altKey: true, code: 'KeyA' })
  assert.deepEqual(resolveActionMenuKey(alt, state({ typing: true })), { type: 'toggle' })
  assert.equal(resolveActionMenuKey(press('a', { ctrlKey: true }), state()), null)
  assert.equal(resolveActionMenuKey(press('a', { repeat: true }), state()), null)
})

test('digits pick a card only while the bar is shown', () => {
  assert.equal(resolveActionMenuKey(press('1'), state()), null)
  assert.deepEqual(resolveActionMenuKey(press('1'), state({ pinned: true })), { type: 'slot', index: 0 })
  assert.deepEqual(resolveActionMenuKey(press('9'), state({ hovered: true })), { type: 'slot', index: 8 })
  assert.deepEqual(resolveActionMenuKey(press('0'), state({ pinned: true })), { type: 'slot', index: 9 })
  const azerty = press('é', { code: 'Digit2' })
  assert.deepEqual(resolveActionMenuKey(azerty, state({ pinned: true })), { type: 'slot', index: 1 })
})

test('a resting mouse does not take digits from a text field', () => {
  assert.equal(resolveActionMenuKey(press('3'), state({ hovered: true, typing: true })), null)
  assert.deepEqual(resolveActionMenuKey(press('3'), state({ pinned: true, typing: true })), { type: 'slot', index: 2 })
})

test('Escape or typing on puts a pinned bar away', () => {
  assert.deepEqual(resolveActionMenuKey(press('Escape'), state({ pinned: true })), { type: 'close' })
  assert.equal(resolveActionMenuKey(press('Escape'), state({ hovered: true })), null)
  assert.deepEqual(resolveActionMenuKey(press('x'), state({ pinned: true, typing: true })), { type: 'typed' })
  assert.equal(resolveActionMenuKey(press('Shift', { shiftKey: true }), state({ pinned: true, typing: true })), null)
})

test('cards are numbered 1-9, then 0', () => {
  assert.deepEqual([0, 8, 9, 10].map(slotKey), ['1', '9', '0', null])
})
