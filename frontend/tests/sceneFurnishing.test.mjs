import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/components/editor/scenes/sceneFurnishing.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_sceneFurnishing.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })
const { bareScenes, mergeDecorations, MAX_DECORATIONS } = await import(tempFile.href)

test('merging skips blanks and repeats and keeps the order', () => {
  assert.deepEqual(mergeDecorations(['rug'], [' Rug ', '', 'lamp', 'LAMP', 'clock']), ['rug', 'lamp', 'clock'])
})

test('merging never exceeds the limit', () => {
  const merged = mergeDecorations(['a', 'b'], ['c', 'd', 'e', 'f', 'g', 'h', 'i'])
  assert.equal(merged.length, MAX_DECORATIONS)
  assert.equal(merged.at(-1), 'g')
})

test('only scenes without decorations are furnished in bulk', () => {
  const scenes = [{ id: 'A', decorations: [] }, { id: 'B', decorations: ['rug'] }]
  assert.deepEqual(bareScenes(scenes).map((scene) => scene.id), ['A'])
})
