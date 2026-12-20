import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/components/editor/features/featureSwitches.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_featureSwitches.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })

const { switchState, withSwitch, sameSwitches, appliesNow } = await import(tempFile.href)

test('a missing or unknown stored value reads as auto', () => {
  assert.equal(switchState(null, 'audio'), 'auto')
  assert.equal(switchState({ audio: 'maybe' }, 'audio'), 'auto')
  assert.equal(switchState({ audio: 'off' }, 'audio'), 'off')
})

test('setting auto removes the stored value and an empty result is null', () => {
  assert.equal(withSwitch({ audio: 'off' }, 'audio', 'auto'), null)
  assert.deepEqual(withSwitch({ audio: 'off' }, 'cutscenes', 'on'), { audio: 'off', cutscenes: 'on' })
})

test('only on and off survive the change', () => {
  assert.deepEqual(withSwitch({ audio: 'auto', x: 'yes' }, 'fast_travel', 'off'), { fast_travel: 'off' })
})

test('switch sets are the same regardless of order, null and auto', () => {
  assert.equal(sameSwitches(null, {}), true)
  assert.equal(sameSwitches({ audio: 'auto' }, null), true)
  assert.equal(sameSwitches({ audio: 'off', cutscenes: 'on' }, { cutscenes: 'on', audio: 'off' }), true)
  assert.equal(sameSwitches({ audio: 'off' }, null), false)
  assert.equal(sameSwitches(null, { audio: 'on' }), false)
})

test('applies now follows the state, and auto follows the content', () => {
  assert.equal(appliesNow('auto', true), true)
  assert.equal(appliesNow('auto', false), false)
  assert.equal(appliesNow('on', false), true)
  assert.equal(appliesNow('off', true), false)
})
