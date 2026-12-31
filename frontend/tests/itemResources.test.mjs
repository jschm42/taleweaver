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

const resourceHelperFile = writeTemp(
  '__temp_itemResource.mjs',
  transpile('../src/components/game/sheet/itemResource.ts'),
)
const resourceFormFile = writeTemp(
  '__temp_useItemResourceForm.mjs',
  transpile('../src/composables/editor/useItemResourceForm.ts'),
)
const apiDefsFile = writeTemp(
  '__temp_twScriptApiDefinitions_resources.mjs',
  transpile('../src/utils/twScriptApiDefinitions.ts'),
)

const { itemResourceOf, isResourceEmpty, formatResourceShort, formatResourceFull } = await import(
  resourceHelperFile.href
)
const { normalizeItemResource } = await import(resourceFormFile.href)
const { TW_NAMESPACES, PROXY_ITEMS } = await import(apiDefsFile.href)

test('itemResource helpers format live and metadata resource views', () => {
  assert.equal(itemResourceOf(null), null)
  assert.equal(formatResourceShort({ name: 'Coin' }), '')

  const lantern = {
    name: 'Brass Lantern',
    resource: { label: 'Oil', current: 3, max: 5, cost_per_use: 1, empty_message: 'Dry.' },
  }
  assert.equal(formatResourceShort(lantern), '3/5')
  assert.equal(formatResourceFull(lantern), 'Oil: 3 / 5')
  assert.equal(isResourceEmpty(lantern), false)

  const empty = { name: 'Wand', metadata_json: { resource: { max: 4, current: 0 } } }
  assert.equal(formatResourceShort(empty), '0/4')
  assert.equal(formatResourceFull(empty), 'Charges: 0 / 4')
  assert.equal(isResourceEmpty(empty), true)
})

test('normalizeItemResource clamps values and rejects invalid configs', () => {
  assert.equal(normalizeItemResource(null), null)
  assert.equal(normalizeItemResource({ max: 0 }), null)
  assert.deepEqual(
    normalizeItemResource({ label: '  Bolts  ', max: 12, current: 99, cost_per_use: -2, empty_message: '  Out! ' }),
    { label: 'Bolts', max: 12, current: 12, cost_per_use: 0, empty_message: 'Out!' },
  )
  assert.deepEqual(normalizeItemResource({ max: 5 }), {
    label: 'Charges',
    max: 5,
    current: 5,
    cost_per_use: 1,
    empty_message: '',
  })
})

test('twScriptApiDefinitions exposes item resource API on objects and ObjectProxy', () => {
  const objectNames = TW_NAMESPACES.objects.items.map((item) => item.name)
  for (const expected of ['spend', 'refill', 'is_empty']) {
    assert.ok(objectNames.includes(expected), `Missing tw.objects.${expected}`)
  }
  const proxyNames = PROXY_ITEMS.ObjectProxy.map((item) => item.name)
  for (const expected of [
    'resource',
    'resource_current',
    'charges',
    'resource_max',
    'resource_label',
    'is_empty',
    'set_resource',
    'spend',
    'refill',
  ]) {
    assert.ok(proxyNames.includes(expected), `Missing ObjectProxy.${expected}`)
  }
})
