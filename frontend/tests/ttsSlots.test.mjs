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
const ttsTypes = transpile('../src/types/tts.ts', './__temp_ttsSlots_types.mjs')

const { buildSpeechSegments, buildSegmentRequests, slotForSpeaker } = await import(ttsText.href)
const { effectiveTtsSlotConfig, normalizeTtsSlotConfig, normalizeTtsSlotOverrides } = await import(ttsTypes.href)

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

test('an empty model id survives normalization (OpenAI-compatible server default)', () => {
  const config = normalizeTtsSlotConfig({ provider: 'custom_openai', selected_model: '' })

  assert.equal(config.provider, 'custom_openai')
  assert.equal(config.selected_model, '')
  assert.equal(config.custom_openai_format, 'mp3')
  assert.deepEqual(config.browser_character_voices, [])
})

test('unknown fields and empty slots are dropped from session overrides', () => {
  const overrides = normalizeTtsSlotOverrides({
    dialogue: { provider: 'elevenlabs', selected_model: 'eleven_v4', custom_openai_url: 'http://x' },
    narration: {},
    other: { provider: 'google' },
  })

  assert.deepEqual(Object.keys(overrides), ['dialogue'])
  assert.equal(overrides.dialogue.provider, 'elevenlabs')
  assert.equal('custom_openai_url' in overrides.dialogue, false)
})

test('a session setup wins over the admin default of its slot', () => {
  const admin = normalizeTtsSlotConfig({ provider: 'google', selected_voice: 'Puck' })

  const effective = effectiveTtsSlotConfig(admin, { provider: 'elevenlabs', elevenlabs_voice_id: 'v' })

  assert.equal(effective.provider, 'elevenlabs')
  assert.equal(effective.elevenlabs_voice_id, 'v')
  assert.equal(effective.selected_voice, 'Puck')
})
