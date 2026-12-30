import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const tempFiles = []

/** Transpiles a TypeScript source into a temp module the test can import. */
function transpile(sourcePath, outName, replacements = {}) {
  const source = readFileSync(new URL(sourcePath, import.meta.url), 'utf8')
  let js = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  for (const [from, to] of Object.entries(replacements)) js = js.replaceAll(from, to)
  const out = new URL(outName, import.meta.url)
  writeFileSync(out, js)
  tempFiles.push(out)
  return out
}

after(() => {
  for (const file of tempFiles) {
    try { unlinkSync(file) } catch { /* best-effort cleanup */ }
  }
})

transpile('../src/utils/speakerNames.ts', './__temp_ttsSlots_speakerNames.mjs')
transpile('../src/utils/speakerLabel.ts', './__temp_ttsSlots_speakerLabel.mjs')
const ttsText = transpile('../src/services/ttsText.ts', './__temp_ttsSlots_ttsText.mjs', {
  "'@/utils/speakerNames'": "'./__temp_ttsSlots_speakerNames.mjs'",
  "'@/utils/speakerLabel'": "'./__temp_ttsSlots_speakerLabel.mjs'",
})

const { buildSpeechSegments, buildSegmentRequests, slotForSpeaker } = await import(ttsText.href)

test('narration paragraphs use the narration slot, spoken lines the dialogue slot', () => {
  const text = [
    'The tavern falls silent as the door swings open.',
    '',
    'Innkeeper: We are closed for the night!',
  ].join('\n')

  const requests = buildSegmentRequests(buildSpeechSegments(text), {})

  assert.deepEqual(
    requests.map((request) => request.slot),
    ['narration', 'dialogue'],
  )
  assert.equal(requests[1].speaker, 'Innkeeper')
})

test('a speaker label in every paragraph makes every segment dialogue', () => {
  const requests = buildSegmentRequests(buildSpeechSegments('Guard: Halt!\n\nGuard: State your name.'), {})

  assert.deepEqual(
    requests.map((request) => request.slot),
    ['dialogue', 'dialogue'],
  )
})

test('system notes and the Game Master label stay in the narration slot', () => {
  assert.equal(slotForSpeaker('System'), 'narration')
  assert.equal(slotForSpeaker('Game Master'), 'narration')
  assert.equal(slotForSpeaker('Innkeeper'), 'dialogue')
  assert.equal(slotForSpeaker(undefined), 'narration')
  const requests = buildSegmentRequests(buildSpeechSegments('System: You gained 10 XP.'), {})
  assert.equal(requests[0].slot, 'narration')
})

test('a known speaker keeps a line that addresses somebody by name', () => {
  const [segment, ...rest] = buildSpeechSegments('Helena: run!', true)

  assert.equal(rest.length, 0)
  assert.deepEqual([segment.speaker, segment.text], [undefined, 'Helena: run!'])
})
