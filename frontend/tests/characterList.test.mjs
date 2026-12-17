import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/components/editor/characters/characterList.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_characterList.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })
const { characterTypeOptions, matchesCharacter, partyOptions } = await import(tempFile.href)

const tom = { id: 'NPC_7', name: 'Tom Barrow', role: 'Smith', npc_type: 'HUMANOID', metadata_json: { companion: { starts_in_party: true } } }
const rat = { id: 'RAT', name: 'Cellar Rat', npc_type: 'ANIMAL', metadata_json: {} }
const voice = { id: 'VOICE', name: null, npc_type: null }

test('the search matches ID, name, role and type, every word, ignoring case', () => {
  assert.equal(matchesCharacter(tom, 'npc_7', '', ''), true)
  assert.equal(matchesCharacter(tom, 'smith TOM', '', ''), true)
  assert.equal(matchesCharacter(rat, 'animal', '', ''), true)
  assert.equal(matchesCharacter(rat, 'tom', '', ''), false)
  assert.equal(matchesCharacter(voice, '', '', ''), true)
})

test('type and party filter combine with the search', () => {
  assert.equal(matchesCharacter(tom, 'tom', 'HUMANOID', 'companion'), true)
  assert.equal(matchesCharacter(tom, '', '', 'other'), false)
  assert.equal(matchesCharacter(rat, '', '', 'other'), true)
  assert.equal(matchesCharacter(rat, '', 'MONSTER', ''), false)
})

test('the options carry counts', () => {
  assert.deepEqual(characterTypeOptions([tom, rat, voice]).map((o) => o.label), ['All types', 'Animal (1)', 'Humanoid (2)'])
  assert.deepEqual(partyOptions([tom, rat, voice]).map((o) => o.label), ['Everyone', 'Companions (1)', 'Other NPCs (2)'])
})
