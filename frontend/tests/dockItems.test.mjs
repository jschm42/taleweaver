import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const file = new URL('./__temp_dockTypes.mjs', import.meta.url)
const source = readFileSync(new URL('../src/components/game/immersive/dockTypes.ts', import.meta.url), 'utf8')
writeFileSync(
  file,
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText,
)
after(() => unlinkSync(file))
const { splitDockItems } = await import(file.href)

const items = ['quests', 'map', 'hero', 'hints', 'log', 'rest', 'debug'].map((id) => ({ id }))
const ids = (list) => list.map((item) => item.id)

test('the wide dock shows every card', () => {
  const { bar, more } = splitDockItems(items, false)
  assert.deepEqual(ids(bar), ids(items))
  assert.deepEqual(more, [])
})

test('on phones the less used cards move into the More menu, none is lost', () => {
  const { bar, more } = splitDockItems(items, true)
  assert.deepEqual(ids(bar), ['quests', 'map', 'hero', 'log'])
  assert.deepEqual(ids(more), ['hints', 'rest', 'debug'])
})
