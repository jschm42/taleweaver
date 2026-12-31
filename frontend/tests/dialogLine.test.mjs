import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/utils/dialogLine.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_dialogLine.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })
const { choiceSpeech, dialogLineMessage, liveChoiceLabel, spokenChoice } = await import(tempFile.href)

const place = { sceneId: 'OFFICE', sequenceId: 'SEQ_1' }
const dialog = { id: 'd1', prompt: 'Who?', speaker: 'Evelyn', line: 'Evelyn: "Who?"', options: [] }

test('only a dialog with a speaker line becomes a story message', () => {
  const message = dialogLineMessage(dialog, place)
  assert.equal(message.content, 'Evelyn: "Who?"')
  assert.equal(message.scene_id, 'OFFICE')
  assert.equal(dialogLineMessage({ ...dialog, line: null }, place), null)
  assert.equal(dialogLineMessage(null, place), null)
})

test('an option is spoken without notes, code and outer quotes', () => {
  assert.equal(choiceSpeech("I'll take the sword. [250 Gold]"), "I'll take the sword.")
  assert.equal(choiceSpeech('"Fair enough."'), 'Fair enough.')
  assert.equal(choiceSpeech('Run `ls` **now**'), 'Run ls now')
  assert.equal(choiceSpeech('[Leave]'), '')
})

test('only a quoted answer is shown as speech, without the prefix', () => {
  assert.equal(spokenChoice('[Choice] "Nobody." [250 Gold]'), 'Nobody.')
  assert.equal(spokenChoice('[Choice] Red'), null)
  assert.equal(spokenChoice('[Choice] You nod. "Fine."'), null)
  assert.equal(spokenChoice('"Nobody."'), null)
})

test('a live choice counts only right behind the line it answers', () => {
  const line = dialogLineMessage(dialog, place)
  const choice = { role: 'user', content: '[Choice] "Nobody."' }
  assert.equal(liveChoiceLabel([line, choice]), '"Nobody."')
  assert.equal(liveChoiceLabel([line, { ...choice, id: 'saved' }]), null)
  assert.equal(liveChoiceLabel([{ role: 'system', content: 'x', _key: 'msg-1' }, choice]), null)
})
