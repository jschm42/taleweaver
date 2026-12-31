import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const temporary = []
async function load(path) {
  const file = new URL(`./__temp_${path.split('/').at(-1)}.mjs`, import.meta.url)
  const source = readFileSync(new URL(`../src/${path}.ts`, import.meta.url), 'utf8')
  const options = { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 }
  writeFileSync(file, ts.transpileModule(source, { compilerOptions: options }).outputText)
  temporary.push(file)
  return import(file.href)
}
after(() => temporary.forEach((file) => unlinkSync(file)))

const drafts = await load('composables/editor/assistant/assistantDrafts')
const chat = await load('composables/editor/assistant/assistantConversation')
const { renderMarkdown } = await load('utils/markdown')

const message = (id, role, extra = {}) => ({ id, role, text: `text ${id}`, ...extra })

test('only changed form values count as unsaved', () => {
  const saved = { name: 'Mira', tags: ['a'], note: null }
  assert.deepEqual(drafts.changedValues({ name: 'Mira V.', tags: ['a'], note: null }, saved), { name: 'Mira V.' })
  assert.deepEqual(drafts.changedValues(null, saved), {})
})

test('values that would not fit are left out, the largest first', () => {
  const sent = drafts.valuesToSend({ plot: 'x'.repeat(60000), title: 'Harbour', original_prompt: 'secret' })
  assert.deepEqual(sent, { title: 'Harbour' })
})

test('patched fields belong to the open element only', () => {
  const patches = [
    { target_type: 'sequence', target_id: 'seq_1', field_updates: { 'soft_rules.R1.script': 'x', title: 'New' } },
    { target_type: 'sequence', target_id: 'SEQ_2', field_updates: { walkthrough: 'x' } },
    { target_type: 'adventure', target_id: null, field_updates: { teaser: 'x' } },
  ]
  assert.deepEqual(drafts.patchedFields(patches, 'sequence', 'SEQ_1'), ['soft_rules', 'title'])
  assert.deepEqual(drafts.patchedFields(patches, 'adventure', undefined), ['teaser'])
  assert.deepEqual(drafts.withoutFields({ title: 'a', note: 'b' }, ['title']), { note: 'b' })
})

test('failed exchanges and summarized messages stay out of the history', () => {
  const conversation = {
    messages: [message('1', 'user'), message('2', 'assistant'), message('3', 'user'), message('4', 'assistant', { failed: true }), message('5', 'user')],
    summary: 'old',
    summarized: 1,
  }
  assert.deepEqual(chat.historyMessages(conversation).map((m) => m.id), ['2', '5'])
})

test('the summary covers the messages the server summarized', () => {
  const conversation = { messages: ['1', '2', '3', '4'].map((id) => message(id, 'user')), summary: '', summarized: 0 }
  const sent = conversation.messages.slice(0, 3)
  chat.applySummary(conversation, sent, 'short', 2)
  assert.equal(conversation.summary, 'short')
  assert.equal(conversation.summarized, 2)
  chat.applySummary(conversation, sent, 'ignored', 0)
  assert.equal(conversation.summary, 'short')
})

test('proposals come along in the history with their state', () => {
  const proposal = { title: 'Darker', summary: '', patches: [{ target_type: 'npc', target_id: 'MIRA', field_updates: { goal: 'Hide' } }] }
  const text = chat.historyText(message('1', 'assistant', { proposals: [proposal], applied: [0] }))
  assert.match(text, /Darker/)
  assert.match(text, /applied by the author/)
  assert.match(text, /"goal":"Hide"/)
})

test('the token estimate counts the summary and the open messages only', () => {
  const messages = [message('1', 'user', { text: 'x'.repeat(4000) }), message('2', 'user', { text: 'y'.repeat(40) })]
  assert.equal(chat.historyTokens({ messages, summary: 's'.repeat(40), summarized: 1 }), 20)
})

test('trimming keeps the newest messages and the summary position', () => {
  const messages = Array.from({ length: 90 }, (_, i) => message(String(i), 'user'))
  const result = chat.trimmed({ messages, summary: 's', summarized: 20 })
  assert.equal(result.messages.length, 80)
  assert.equal(result.messages[0].id, '10')
  assert.equal(result.summarized, 10)
})

test('ids keep their underscores in Markdown', () => {
  assert.match(renderMarkdown('The OLD_BRASS_KEY is _here_.').html, /OLD_BRASS_KEY is <em>here<\/em>/)
})
