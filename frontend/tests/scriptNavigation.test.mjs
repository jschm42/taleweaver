import { test } from 'node:test'
import assert from 'node:assert/strict'
import { ref } from 'vue'
import { loadModule } from './helpers/loadSfc.mjs'

const { collectScriptEntities, filterScriptEntities, idLiteral } = await loadModule(
  '../src/components/editor/scripting/scriptEntities.ts', import.meta.url,
)
const { useScriptNavigation } = await loadModule(
  '../src/components/editor/scripting/useScriptNavigation.ts', import.meta.url,
)

const entities = collectScriptEntities({
  references: [
    { id: 'DOCKS', name: 'Old Docks', type: 'SCENE' },
    { id: 'IRON_KEY', name: 'Rusted key', type: 'OBJECT', sceneLabel: 'Old Docks' },
  ],
  exits: [{ id: 'E1', label: 'Gate', from_scene_id: 'DOCKS', to_scene_id: 'TOWN' }],
  quests: [{ id: 'Q1', title: 'Find Mara' }, null, { title: 'no id' }],
  chapters: undefined,
})

test('collects references, exits with their route and quests; skips entries without id', () => {
  assert.deepEqual(entities.map((e) => `${e.type}:${e.id}`), ['SCENE:DOCKS', 'OBJECT:IRON_KEY', 'EXIT:E1', 'QUEST:Q1'])
  assert.equal(entities[2].detail, 'Old Docks → TOWN')
  assert.equal(entities[3].name, 'Find Mara')
})

test('filters by every word across id, name and place, and by type', () => {
  const ids = (query, type = 'ALL') => filterScriptEntities(entities, query, type).map((e) => e.id)
  assert.deepEqual(ids('key docks'), ['IRON_KEY'])
  assert.deepEqual(ids('docks'), ['DOCKS', 'IRON_KEY', 'E1'])
  assert.deepEqual(ids('docks', 'SCENE'), ['DOCKS'])
  assert.deepEqual(ids('nothing'), [])
})

test('quotes an id unless the cursor stands at a quote', () => {
  assert.equal(idLiteral('A', '(', ')'), "'A'")
  assert.equal(idLiteral('A', '', ''), "'A'")
  assert.equal(idLiteral('A', '"', '"'), 'A')
  assert.equal(idLiteral('A', 'x', "'"), 'A')
})

function textareaSetup(code, start, end = start) {
  const textarea = {
    value: code, selectionStart: start, selectionEnd: end, focused: false,
    focus() { this.focused = true },
    setSelectionRange(from, to) { this.selectionStart = from; this.selectionEnd = to },
  }
  const codeRef = ref(code)
  const navigation = useScriptNavigation(ref(null), ref(textarea), codeRef, (next) => {
    codeRef.value = next
    textarea.value = next
  })
  return { textarea, codeRef, navigation }
}

test('fallback textarea: replaces the selection and puts the cursor behind the id', async () => {
  const { textarea, codeRef, navigation } = textareaSetup('tw.npcs.get("OLD")', 13, 16)
  await navigation.insertId('MARA')
  assert.equal(codeRef.value, 'tw.npcs.get("MARA")')
  assert.equal(textarea.selectionStart, 17)
  assert.equal(textarea.focused, true)
})

test('fallback textarea: jumps to the name of a function', () => {
  const { textarea, navigation } = textareaSetup('x = 1\ndef greet():\n    pass', 0)
  navigation.jumpTo(navigation.functions.value[0])
  assert.equal(textarea.value.slice(textarea.selectionStart), 'greet():\n    pass')
})

test('CodeMirror: inserts at the cursor and jumps with zero-based lines', async () => {
  const calls = []
  const cm = {
    getCursor: () => ({ line: 0, ch: 12 }),
    getLine: () => 'tw.npcs.get()',
    replaceSelection: (text) => calls.push(['insert', text]),
    setCursor: (pos) => calls.push(['cursor', pos]),
    scrollIntoView: () => {},
    focus: () => {},
  }
  const navigation = useScriptNavigation(ref(cm), ref(null), ref('\ndef a(): pass'), () => {})
  await navigation.insertId('MARA')
  navigation.jumpTo(navigation.functions.value[0])
  assert.deepEqual(calls, [['insert', "'MARA'"], ['cursor', { line: 1, ch: 4 }]])
})
