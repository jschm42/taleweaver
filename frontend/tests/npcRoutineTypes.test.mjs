import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/components/editor/entity/npcRoutineTypes.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_npcRoutineTypes.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })

const { routineTimeline, routineSavePayload, routineFormFromNpc, toggleDay, windowsFromTemplate, ROUTINE_TEMPLATES } =
  await import(tempFile.href)

const places = (segments) => segments.map((s) => [s.start / 60, s.end / 60, s.index])

test('the timeline shows windows, gaps and a window across midnight', () => {
  const routine = [
    { from: '08:00', to: '18:00', scene_id: 'BAKERY' },
    { from: '22:00', to: '07:00', scene_id: 'HOME' },
  ]
  assert.deepEqual(places(routineTimeline(routine, null)), [
    [0, 7, 1], [7, 8, null], [8, 18, 0], [18, 22, null], [22, 24, 1],
  ])
})

test('weekday windows belong to the day they start on', () => {
  const routine = [{ from: '22:00', to: '03:00', scene_id: 'CLUB', days: ['FRI'] }]
  assert.deepEqual(places(routineTimeline(routine, 'FRI')), [[0, 3, null], [3, 22, null], [22, 24, 0]])
  assert.deepEqual(places(routineTimeline(routine, 'SAT')), [[0, 3, 0], [3, 22, null], [22, 24, null]])
  assert.ok(routineTimeline(routine, null).every((s) => s.index === null))
})

test('equal times cover the whole day', () => {
  assert.deepEqual(places(routineTimeline([{ from: '00:00', to: '00:00', scene_id: 'X' }], null)), [[0, 24, 0]])
})

test('saving drops windows without a scene and loading fills missing fields', () => {
  assert.deepEqual(routineSavePayload({ routine: [{ from: '08:00', to: '09:00', scene_id: '' }] }), {
    routine: [], stay_while_engaged: false,
  })
  const form = routineFormFromNpc({}, { routine: [{ from: '08:00', to: '09:00', scene_id: 'X' }], stay_while_engaged: true })
  assert.equal(form.stay_while_engaged, true)
  assert.deepEqual(form.routine[0].days, [])
})

test('days stay in week order and templates start at the own scene', () => {
  assert.deepEqual(toggleDay(['SUN'], 'MON'), ['MON', 'SUN'])
  assert.deepEqual(toggleDay(['MON'], 'MON'), [])
  assert.ok(windowsFromTemplate(ROUTINE_TEMPLATES[0], 'HOME').every((w) => w.scene_id === 'HOME'))
})
