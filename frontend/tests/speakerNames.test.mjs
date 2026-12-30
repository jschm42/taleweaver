import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/utils/speakerNames.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_speakerNames.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })
const { isShortNameOf, uniqueShortNameMatch } = await import(tempFile.href)

test('a contiguous whole-word run anywhere in the name is a short name', () => {
  assert.ok(isShortNameOf('Pip Fenwick', 'Professor Pip Fenwick'))
  assert.ok(isShortNameOf('Fenwick', 'Professor Pip Fenwick'))
  assert.ok(isShortNameOf('Grimsby', 'Grimsby the Gargoyle'))
  assert.ok(isShortNameOf('Professor Pip Fenwick', 'Pip Fenwick'))
  assert.ok(isShortNameOf('Dr Holmes', 'Dr. Holmes the Elder'))
})

test('partial words, gaps and identical names are no short names', () => {
  assert.ok(!isShortNameOf('Fen', 'Professor Pip Fenwick'))
  assert.ok(!isShortNameOf('Professor Fenwick', 'Professor Pip Fenwick'))
  assert.ok(!isShortNameOf('Pip Fenwick', 'Pip Fenwick'))
  assert.ok(!isShortNameOf('', 'Pip'))
})

test('only an unambiguous candidate is returned', () => {
  const npcs = [{ name: 'Professor Pip Fenwick' }, { name: 'Lab Rat' }, { name: 'Captain Vex' }, { name: 'Captain Rook' }]
  const nameOf = (npc) => npc.name
  assert.equal(uniqueShortNameMatch('Pip Fenwick', npcs, nameOf), npcs[0])
  assert.equal(uniqueShortNameMatch('Captain', npcs, nameOf), undefined)
  assert.equal(uniqueShortNameMatch('Bram', npcs, nameOf), undefined)
})

test('left out first names and stage directions still find the character', () => {
  const npcs = [{ name: 'Dr. Helena Marsh' }, { name: 'Elias "Red" Thorn' }, { name: 'Captain Vex' }]
  const nameOf = (npc) => npc.name
  assert.equal(uniqueShortNameMatch('Dr. Marsh', npcs, nameOf), npcs[0])
  assert.equal(uniqueShortNameMatch('Doctor Marsh', npcs, nameOf), npcs[0])
  assert.equal(uniqueShortNameMatch('Dr. Helena Marsh (over the radio)', npcs, nameOf), npcs[0])
  assert.equal(uniqueShortNameMatch('Marsh (whispering)', npcs, nameOf), npcs[0])
  assert.equal(uniqueShortNameMatch("Vex's voice", npcs, nameOf), npcs[2])
  assert.equal(uniqueShortNameMatch('Elias Thorn', npcs, nameOf), npcs[1])
})

test('loose names never guess between characters or against the title', () => {
  const family = [{ name: 'Dr. Helena Marsh' }, { name: 'Dr. Peter Marsh' }]
  const nameOf = (npc) => npc.name
  assert.equal(uniqueShortNameMatch('Dr. Marsh', family, nameOf), undefined)
  assert.equal(uniqueShortNameMatch('Mrs. Marsh', [family[0]], nameOf), undefined)
  assert.equal(uniqueShortNameMatch('Doctor', [family[0]], nameOf), undefined)
  assert.equal(uniqueShortNameMatch('Radio', family, nameOf), undefined)
})
