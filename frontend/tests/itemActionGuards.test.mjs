import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

function transpile(relPath) {
  const source = readFileSync(new URL(relPath, import.meta.url), 'utf8')
  return ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
}

const tempFiles = []
function writeTemp(name, content) {
  const file = new URL(`./${name}`, import.meta.url)
  writeFileSync(file, content)
  tempFiles.push(file)
  return file
}

after(() => {
  for (const file of tempFiles) {
    try {
      unlinkSync(file)
    } catch {
      /* best-effort cleanup */
    }
  }
})

const guardsFile = writeTemp(
  '__temp_useItemActionGuardsForm.mjs',
  transpile('../src/composables/editor/useItemActionGuardsForm.ts'),
)
const apiDefsFile = writeTemp(
  '__temp_twScriptApiDefinitions_guards.mjs',
  transpile('../src/utils/twScriptApiDefinitions.ts'),
)

const { normalizeActionGuards, ACTION_GUARD_OPTIONS } = await import(guardsFile.href)
const { TW_NAMESPACES } = await import(apiDefsFile.href)

test('normalizeActionGuards handles dicts, lists, filtering and limits', () => {
  assert.deepEqual(normalizeActionGuards(null), {})
  assert.deepEqual(normalizeActionGuards('bad'), {})

  const fromDict = normalizeActionGuards({
    UNEQUIP: { expression: ' tw.flags.get("OPEN") ', fail_message: ' Locked. ' },
    bogus: { expression: 'True' },
    drop: { expression: '   ', fail_message: 'Ignored' },
  })
  assert.deepEqual(fromDict, {
    unequip: { expression: 'tw.flags.get("OPEN")', fail_message: 'Locked.' },
  })

  const fromList = normalizeActionGuards([
    { action: 'equip', expression: 'True', fail_message: 'No' },
    { action: 'unknown', expression: 'True' },
  ])
  assert.deepEqual(fromList, {
    equip: { expression: 'True', fail_message: 'No' },
  })

  assert.equal(ACTION_GUARD_OPTIONS.length, 6)
})

test('twScriptApiDefinitions exposes tw.player equipment inspection API', () => {
  const playerNames = TW_NAMESPACES.player.items.map((item) => item.name)
  for (const expected of ['equipment', 'equipped_ids', 'equipped', 'has_equipped', 'equipped_slot']) {
    assert.ok(playerNames.includes(expected), `Missing tw.player.${expected}`)
  }
})
