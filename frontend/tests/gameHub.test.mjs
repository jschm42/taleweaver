import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/composables/useGameHub.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_gameHub.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })
const { useGameHub, resolveHubShortcut, HUB_SHORTCUTS, HUB_TAB_IDS } = await import(tempFile.href)

const input = { tagName: 'INPUT', type: 'text', isContentEditable: false }
const checkbox = { tagName: 'INPUT', type: 'checkbox', isContentEditable: false }
const body = { tagName: 'BODY', isContentEditable: false }

function key(k, extra = {}) {
  return { key: k, code: `Key${k.toUpperCase()}`, altKey: false, ctrlKey: false, metaKey: false, shiftKey: false, target: body, ...extra }
}

test('every page has its own key, none taken by the game', () => {
  const keys = HUB_TAB_IDS.map((tab) => HUB_SHORTCUTS[tab])
  assert.equal(new Set([...keys, 'I', 'H']).size, keys.length + 2)
  for (const taken of ['V', 'B', 'T', 'L', 'A']) assert.ok(!keys.includes(taken), taken)
})

test('a plain letter opens its page outside text fields only', () => {
  assert.equal(resolveHubShortcut(key('m')), 'map')
  assert.equal(resolveHubShortcut(key('q', { target: checkbox })), 'quests')
  assert.equal(resolveHubShortcut(key('h')), 'hint')
  assert.equal(resolveHubShortcut(key('m', { target: input })), null)
})

test('Alt+letter works in text fields and reads the physical key', () => {
  assert.equal(resolveHubShortcut(key('µ', { code: 'KeyM', altKey: true, target: input })), 'map')
  assert.equal(resolveHubShortcut(key('i', { altKey: true })), 'inventory')
})

test('other modifiers, repeats and unknown keys open nothing', () => {
  assert.equal(resolveHubShortcut(key('m', { ctrlKey: true })), null)
  assert.equal(resolveHubShortcut(key('m', { shiftKey: true })), null)
  assert.equal(resolveHubShortcut(key('m', { repeat: true })), null)
  assert.equal(resolveHubShortcut(key('x')), null)
})

test('page flags are views of the one open page', () => {
  const hub = useGameHub()
  const map = hub.flag('map')
  const quests = hub.flag('quests')
  map.value = true
  assert.equal(hub.activeTab.value, 'map')
  quests.value = true
  assert.equal(map.value, false)
  map.value = false // closing a page that is not shown changes nothing
  assert.equal(hub.activeTab.value, 'quests')
  quests.value = false
  assert.equal(hub.activeTab.value, null)
})
