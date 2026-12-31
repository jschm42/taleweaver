import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/components/editor/checks/checkTypes.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const file = new URL('./__temp_checkTypes.mjs', import.meta.url)
writeFileSync(file, js)
after(() => { try { unlinkSync(file) } catch { /* best-effort cleanup */ } })
const { checkChance, checkFormFields, checkSavePayload, checksForm, emptyCheck, levelOptions } = await import(file.href)

test('the chance matches the table of the spec', () => {
  assert.deepEqual([8, 10, 14, 16].map((value) => checkChance(value, 'easy')), [65, 75, 95, 95])
  assert.deepEqual([8, 10, 14, 16].map((value) => checkChance(value, 'very_hard')), [5, 15, 35, 45])
  assert.equal(checkChance(10, 'medium', 9), checkChance(10, 'medium', 4))
  assert.equal(levelOptions(null)[1].label, 'Medium')
  assert.equal(levelOptions(10)[1].label, 'Medium (55 %)')
})

test('the form is a copy and fills missing fields', () => {
  const stored = [{ id: 'A', attempt: 'Try', bonuses: [{ label: 'x', value: 2 }], outcomes: { narrow: 'y' } }]
  const [check] = checksForm(stored)
  check.bonuses[0].value = 4
  check.outcomes.narrow = 'z'
  assert.equal(stored[0].bonuses[0].value, 2)
  assert.equal(stored[0].outcomes.narrow, 'y')
  assert.equal(check.difficulty, 'medium')
})

test('empty checks are not saved and only characters get red lines', () => {
  const form = checkFormFields({ red_lines: ['a', 'b'] })
  assert.equal(form.red_lines_text, 'a\nb')
  const data = { checks: [emptyCheck(), { ...emptyCheck(), attempt: 'Try' }], red_lines_text: ' a \n\n' }
  const saved = checkSavePayload(data, true)
  assert.equal(saved.checks.length, 1)
  assert.deepEqual(saved.red_lines, ['a'])
  assert.equal('red_lines' in checkSavePayload(data, false), false)
})

test('the entity form loads the checks of characters and items', () => {
  // A form that opens without the stored checks would delete them on the next save.
  const editor = readFileSync(new URL('../src/composables/editor/useAdventureEditor.ts', import.meta.url), 'utf8')
  assert.match(editor, /checkFormFields\(\(selectedNpc \?\? selectedObject\)\?\.metadata_json\)/)
})
