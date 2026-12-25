import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const temps = []
after(() => temps.forEach((file) => { try { unlinkSync(file) } catch { /* best-effort cleanup */ } }))

async function load(path, name) {
  const source = readFileSync(new URL(`../src/components/${path}`, import.meta.url), 'utf8')
  const js = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  const file = new URL(`./__temp_${name}.mjs`, import.meta.url)
  writeFileSync(file, js)
  temps.push(file)
  return import(file.href)
}

const { accessForm, accessPayload } = await load('editor/exitAccessTypes.ts', 'exitAccessTypes')
const { closedNote } = await load('game/immersive/tabs/exitTarget.ts', 'exitTarget')

test('a stored rule survives loading and saving', () => {
  const access = {
    open_hours: [['08:00', '12:00'], ['14:00', '18:00']],
    days: ['MON'],
    requires_npc_present: 'MARA',
    closed_text: 'Shut.',
  }
  assert.deepEqual(accessPayload(accessForm(access)), access)
})

test('no hours and no character means always open', () => {
  assert.deepEqual(accessPayload(accessForm(null)), {})
  assert.deepEqual(accessPayload({ ...accessForm(null), closed_text: 'Shut.', days: ['MON'] }), {})
})

test('days are dropped when only a character is needed', () => {
  const form = { ...accessForm(null), requires_npc_present: 'MARA', days: ['MON'] }
  assert.deepEqual(accessPayload(form).days, [])
})

test('an exit shows as closed only from the outside', () => {
  const edge = { closed: 'closed, opens 08:00', closed_from: 'Street' }
  assert.equal(closedNote(edge, 'STREET'), 'closed, opens 08:00')
  assert.equal(closedNote(edge, 'SHOP'), '')
  assert.equal(closedNote({ closed: null, closed_from: null }, 'STREET'), '')
})
