import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/utils/elevenLabsVoiceSettings.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const { elevenLabsModels, voiceSettingSupport } = await import(
  `data:text/javascript;base64,${Buffer.from(js).toString('base64')}`
)

const eleven = (selected_model) => ({ provider: 'elevenlabs', selected_model })
const google = { provider: 'google', selected_model: 'gemini-3.8-flash-tts' }

test('only the slots that are spoken by ElevenLabs count', () => {
  assert.deepEqual(elevenLabsModels({ ...google, use_separate_dialogue: true, dialogue: eleven('eleven_v4') }), ['eleven_v4'])
  assert.deepEqual(elevenLabsModels({ ...google, use_separate_dialogue: false, dialogue: eleven('eleven_v4') }), [])
  assert.deepEqual(elevenLabsModels(eleven('')), ['eleven_v4'])
})

test('parameters show when at least one model supports them', () => {
  assert.deepEqual(voiceSettingSupport(['eleven_v4_turbo']), { clone: true, delivery: false, coarseStability: false })
  assert.deepEqual(voiceSettingSupport(['eleven_v3']), { clone: false, delivery: false, coarseStability: true })
  assert.deepEqual(voiceSettingSupport(['eleven_v4', 'eleven_multilingual_v2']), { clone: true, delivery: true, coarseStability: false })
})
