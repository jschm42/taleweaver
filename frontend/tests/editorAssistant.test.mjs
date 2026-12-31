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
const cards = await load('composables/editor/assistant/assistantProposals')
const { suggestionsFor, findingMessage } = await load('composables/editor/assistant/assistantSuggestions')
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
  const text = chat.historyText(message('1', 'assistant', { proposals: [proposal], changes: { 0: { id: 'c', findings: [] } } }))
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

const proposalOf = (...patches) => ({ title: 'T', summary: 'S', patches: patches.map((patch) => ({ field_updates: {}, ...patch })) })

test('cards show before and after per field with readable labels', () => {
  const [change] = cards.patchChanges(
    proposalOf({ target_type: 'npc', target_id: 'MIRA', target_name: 'Mira', field_updates: { is_hidden: true }, previous: { is_hidden: false } }),
  )
  assert.equal(change.target, 'Character Mira')
  assert.deepEqual(change.fields[0], { key: '0:is_hidden', field: 'is_hidden', label: 'Is hidden', before: false, after: true })
  assert.equal(cards.fieldLabel('soft_rules.FLIRT.guard_expression'), 'Soft rule FLIRT: guard expression')
  assert.equal(cards.valueText(['a', 'b']), 'a\nb')
})

test('left out fields and patches do not go to the server', () => {
  const proposal = proposalOf(
    { target_type: 'npc', target_id: 'MIRA', field_updates: { goal: 'a', name: 'b' } },
    { target_type: 'scene', target_id: 'HALL', field_updates: { label: 'c' } },
  )
  const { patches } = cards.selectedProposal(proposal, new Set(['0:goal', '1:label']))
  assert.deepEqual(patches.map((patch) => patch.field_updates), [{ name: 'b' }])
})

test('without the new element its follow-up patch is left out too', () => {
  const proposal = proposalOf(
    { target_type: 'new_npc', target_id: 'CAT', field_updates: { name: 'Cat' } },
    { target_type: 'npc', target_id: 'cat', field_updates: { goal: 'Sleep' } },
  )
  assert.equal(cards.selectedProposal(proposal, new Set(['0'])).patches.length, 0)
  assert.equal(cards.selectedProposal(proposal, new Set()).patches.length, 2)
})

test('leaving a new scene out blocks everything that needs it', () => {
  const proposal = proposalOf(
    { target_type: 'new_scene', target_id: 'FLAT', field_updates: { label: 'Flat' } },
    { target_type: 'new_object', target_id: 'LAMP', field_updates: { name: 'Lamp', current_scene_id: 'FLAT' } },
    { target_type: 'new_exit', target_id: 'LOBBY->FLAT', field_updates: { label: 'stairs' } },
    { target_type: 'object', target_id: 'LAMP', field_updates: { is_portable: true } },
    { target_type: 'npc', target_id: 'MIRA', field_updates: { current_scene_id: 'FLAT' } },
    { target_type: 'npc', target_id: 'BRAM', field_updates: { goal: 'Sleep' } },
  )
  const changes = cards.patchChanges(proposal)
  assert.equal(changes[2].target, 'New exit LOBBY → FLAT')
  assert.deepEqual([...cards.blockedChanges(changes, new Set(['0']))], ['1', '2', '3', '4'])
  assert.deepEqual(cards.selectedProposal(proposal, new Set(['0'])).patches.map((patch) => patch.target_id), ['BRAM'])
  assert.equal(cards.selectedProposal(proposal, new Set(['1'])).patches.length, 4)
})

test('a deletion stays in the selection without fields', () => {
  const { patches } = cards.selectedProposal(proposalOf({ target_type: 'delete_npc', target_id: 'MIRA' }), new Set())
  assert.equal(patches.length, 1)
})

test('suggestions fit the state of the element', () => {
  const labels = (element) => suggestionsFor('scene', element, []).map((entry) => entry.label)
  assert.ok(labels({ decorative_objects: [] }).includes('Furnish this room'))
  assert.ok(!labels({ decorative_objects: ['lamp'] }).includes('Furnish this room'))
})

test('findings come first and every page has three to five suggestions', () => {
  const findings = [{ severity: 'error', code: 'x', message: 'The exit to the cellar has no label at all, please add one.' }]
  const [first] = suggestionsFor('exit', {}, findings)
  assert.match(first.label, /^Fix: .*…$/)
  assert.match(first.message, /please add one\.$/)
  const filled = Object.fromEntries(
    ['goal', 'relations', 'on_interact_script', 'conversation_topics', 'decorative_objects', 'walkthrough', 'gm_brief', 'is_locked', 'on_start_sequence_text', 'on_exit_used_text', 'teaser', 'premise'].map((key) => [key, 'x']),
  )
  for (const page of ['npc', 'object', 'scene', 'hero', 'chapter', 'quest', 'region', 'script', 'cutscene', 'world', 'validation', 'tone']) {
    for (const element of [{}, filled]) {
      const count = suggestionsFor(page, element, []).length
      assert.ok(count >= 3 && count <= 5, `${page}: ${count}`)
    }
  }
  assert.match(findingMessage(['a', 'b']), /- a\n- b/)
})
