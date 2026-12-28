import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const tempFiles = []
after(() => tempFiles.forEach((file) => { try { unlinkSync(file) } catch { /* best-effort cleanup */ } }))

async function load(path, name) {
  const source = readFileSync(new URL(`../src/${path}`, import.meta.url), 'utf8')
  const js = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  const file = new URL(`./__temp_${name}.mjs`, import.meta.url)
  writeFileSync(file, js)
  tempFiles.push(file)
  return import(file.href)
}

const { accessFormFrom, accessPayload } = await load('components/editor/exitAccessTypes.ts', 'exitAccessTypes')
const { closureFrom, closureLabel, openingLabel } = await load('utils/exitClosure.ts', 'exitClosure')

test('an access rule survives loading and saving in the editor', () => {
  const access = {
    open_hours: [['08:00', '12:00'], ['14:00', '18:00']],
    days: ['MON'],
    requires_npc_present: 'MARA',
    closed_text: 'The shutters are down.',
  }

  assert.deepEqual(accessPayload(accessFormFrom(access)), access)
})

test('a rule that closes nothing is saved as null', () => {
  assert.equal(accessPayload(accessFormFrom(null)), null)
  assert.equal(accessPayload({ ...accessFormFrom(null), closed_text: 'Shut.' }), null)
  assert.equal(accessPayload({ ...accessFormFrom(null), hours: [{ from: '', to: '18:00' }] }), null)
})

test('only the way in is closed', () => {
  const closed = { from: 'STREET', text: 'It is closed.', opens_at: '08:00', opens_day: '' }

  assert.equal(closureFrom(closed, 'street'), closed)
  assert.equal(closureFrom(closed, 'SHOP'), null)
  assert.equal(closureFrom(null, 'STREET'), null)
})

test('the label names the opening time as far as it is known', () => {
  const closed = { from: 'STREET', text: '', opens_at: '08:00', opens_day: '' }

  assert.equal(closureLabel(closed), 'Closed, opens 08:00')
  assert.equal(closureLabel({ ...closed, opens_day: 'MON' }), 'Closed, opens Mon 08:00')
  assert.equal(openingLabel({ ...closed, opens_day: 'MON' }), 'Opens Mon 08:00')
  assert.equal(closureLabel({ ...closed, opens_at: '' }), 'Closed')
})
