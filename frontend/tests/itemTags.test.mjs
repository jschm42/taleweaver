import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/utils/twScriptApiDefinitions.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_twScriptApiDefinitions_tags.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => {
  try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ }
})

const { TW_NAMESPACES, PROXY_ITEMS } = await import(tempFile.href)

test('twScriptApiDefinitions exposes item tag API across player, inventory, objects and ObjectProxy', () => {
  const player = TW_NAMESPACES.player.items.map((i) => i.name)
  const inventory = TW_NAMESPACES.inventory.items.map((i) => i.name)
  const objects = TW_NAMESPACES.objects.items.map((i) => i.name)
  const objectProxy = PROXY_ITEMS.ObjectProxy.map((i) => i.name)

  assert.ok(player.includes('items_with_tag'))
  assert.ok(player.includes('has_item_with_tag'))
  assert.ok(inventory.includes('with_tag'))
  assert.ok(inventory.includes('has_with_tag'))
  assert.ok(objects.includes('by_tag'))
  assert.ok(objects.includes('with_tag'))
  assert.ok(objectProxy.includes('tags'))
  assert.ok(objectProxy.includes('has_tag'))
})
