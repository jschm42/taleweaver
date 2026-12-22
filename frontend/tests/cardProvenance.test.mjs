import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/utils/cardProvenance.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_cardProvenance.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })
const { provenanceBadges, sourceText } = await import(tempFile.href)

const basedOn = { name: 'Harbor Lantern', author: 'Jane', version: '1.2', origin_id: 'x' }

function labels(state, extra = {}) {
  const item = { state, released_version: null, definition: { based_on: null }, ...extra }
  return provenanceBadges(item).map((badge) => badge.label)
}

test('a source is named with version and author, as far as they are known', () => {
  assert.equal(sourceText(basedOn), 'Harbor Lantern v1.2 by Jane')
  assert.equal(sourceText({ name: 'Cinder Sprite', author: null, version: null, origin_id: 'y' }), 'Cinder Sprite')
})

test('originals, copies and released cards are told apart', () => {
  assert.deepEqual(labels('core'), ['Core card'])
  assert.deepEqual(labels('original', { released_version: '1.0' }), ['Original'])
  assert.deepEqual(labels('own'), [])
  assert.deepEqual(labels('own', { definition: { based_on: basedOn }, released_version: '1.1' }), [
    'Based on Harbor Lantern v1.2 by Jane',
    'Released v1.1',
  ])
  assert.deepEqual(labels('modified'), ['Modified'])
})
