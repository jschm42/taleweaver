import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/components/editor/scenes/sceneList.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_sceneList.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })
const { countByScene, countExits, dynamicScenes, matchesScene, propertyOptions } = await import(tempFile.href)

const bare = { exits: 0, characters: 0, items: 0, hasImage: false, hasScript: false }
const full = { exits: 2, characters: 1, items: 0, hasImage: true, hasScript: true }
const hall = { id: 'HALL', label: 'Great Hall', is_respawn_point: true }
const vault = { id: 'VAULT_2', label: 'Old Vault' }
const factsOf = (scene) => (scene === hall ? full : bare)

test('the search matches ID and name, every word, ignoring case', () => {
  assert.equal(matchesScene(vault, bare, 'vault_2', ''), true)
  assert.equal(matchesScene(vault, bare, 'OLD vault', ''), true)
  assert.equal(matchesScene(vault, bare, 'old hall', ''), false)
  assert.equal(matchesScene(vault, bare, '', ''), true)
})

test('a property narrows the scenes together with the search', () => {
  assert.equal(matchesScene(hall, full, '', 'respawn'), true)
  assert.equal(matchesScene(vault, bare, '', 'respawn'), false)
  assert.equal(matchesScene(vault, bare, '', 'empty'), true)
  assert.equal(matchesScene(hall, full, '', 'empty'), false)
  assert.equal(matchesScene(vault, bare, 'hall', 'no-image'), false)
})

test('only properties that occur are offered, with counts', () => {
  assert.deepEqual(propertyOptions([hall, vault], factsOf).map((o) => o.label), [
    'All scenes', 'Without image (1)', 'Without exits (1)', 'Without characters and items (1)', 'With scripts (1)', 'Revival points (1)',
  ])
})

test('two-way exits count for both scenes, one-way exits for their start', () => {
  const counts = countExits([
    { from_scene_id: 'hall', to_scene_id: 'VAULT_2', exit_type: 'bidirectional' },
    { from_scene_id: 'HALL', to_scene_id: 'VAULT_2', exit_type: 'one_way' },
  ])
  assert.equal(counts.get('HALL'), 2)
  assert.equal(counts.get('VAULT_2'), 1)
  assert.equal(countByScene([{ current_scene_id: 'hall' }, { current_scene_id: 'HALL' }]).get('HALL'), 2)
})

test('dynamic exits to the same target give one entry', () => {
  const exit = { from_scene_id: 'HALL', to_scene_id: 'DYN_1', label: 'Crack', dynamic_zone: { theme: 'caves', max_npcs: 0 } }
  const rooms = dynamicScenes([exit, { ...exit, label: 'Other' }, { from_scene_id: 'HALL', to_scene_id: 'VAULT_2' },
    { ...exit, to_scene_id: 'DYN_2', dynamic_zone: { theme: 'x', enabled: false } }, { ...exit, to_scene_id: 'DYN_3', dynamic_zone: { theme: ' ' } }], () => 'Great Hall')
  assert.equal(rooms.length, 1)
  assert.deepEqual([rooms[0].exitLabel, rooms[0].fromSceneLabel, rooms[0].maxNpcs, rooms[0].maxDepth], ['Crack', 'Great Hall', 0, 3])
})
