import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import { nextTick } from 'vue'
import ts from 'typescript'

const source = readFileSync(new URL('../src/store/audioPreferences.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText

let loads = 0

/** The store as a page load with this browser storage creates it. */
async function load(storage) {
  globalThis.localStorage = {
    getItem: (key) => storage[key] ?? null,
    setItem: (key, value) => { storage[key] = value },
  }
  const file = new URL(`./__temp_audioPreferences_${loads++}.mjs`, import.meta.url)
  writeFileSync(file, js)
  try {
    return await import(file.href)
  } finally {
    unlinkSync(file)
  }
}

test('music and sound effects are switched independently', async () => {
  const storage = {}
  const prefs = await load(storage)
  prefs.audioMuted.value = true
  prefs.setAudioVolume(0)
  await nextTick()
  assert.equal(prefs.sfxMuted.value, false)
  assert.equal(prefs.sfxVolume.value, prefs.AUDIO_DEFAULT_VOLUME)

  prefs.audioMuted.value = false
  prefs.sfxMuted.value = true
  await nextTick()
  const reloaded = await load(storage)
  assert.deepEqual([reloaded.audioMuted.value, reloaded.sfxMuted.value], [false, true])
})

test('sound effects take over the former shared setting once', async () => {
  const storage = { game_audio_muted: '1', game_audio_volume: '0.2' }
  const prefs = await load(storage)
  assert.deepEqual([prefs.sfxMuted.value, prefs.sfxVolume.value], [true, 0.2])

  prefs.audioMuted.value = false
  await nextTick()
  const reloaded = await load(storage)
  assert.deepEqual([reloaded.audioMuted.value, reloaded.sfxMuted.value], [false, true])
})
