import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/components/editor/spawners/spawnerTypes.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const file = new URL('./__temp_spawnerTypes.mjs', import.meta.url)
writeFileSync(file, js)
after(() => { try { unlinkSync(file) } catch { /* best-effort cleanup */ } })
const { emptySpawner, spawnersForm, spawnersPayload } = await import(file.href)

test('a stored spawner survives the form unchanged', () => {
  const stored = {
    id: 'wolf', npc_id: 'WOLF', count: 3, position: 'the ford', open_hours: [['22:00', '05:00']], days: ['SAT'],
    guard_expression: "tw.vars.get('pact') != True", respawn_after: '1d',
  }
  assert.deepEqual(spawnersPayload(spawnersForm([stored])), [stored])
})

test('the payload drops spawners without a character, bounds the copies and ignores days without hours', () => {
  const wolf = { ...emptySpawner(), npc_id: 'WOLF', count: 99, days: ['SAT'] }
  const [saved, ...rest] = spawnersPayload([emptySpawner(), wolf])
  assert.deepEqual([saved.count, saved.days, rest], [10, [], []])
})
