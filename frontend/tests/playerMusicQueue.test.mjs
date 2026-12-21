import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/services/playerMusicQueue.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_playerMusicQueue.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })
const { playlistFor, shouldGiveUp, shuffled, PlaylistCursor } = await import(tempFile.href)

const track = (id) => ({ id, kind: 'url', title: id, artist: null, url: `https://m.example/${id}.mp3` })
const situation = (tracks, shuffle = false) => ({ playlist_id: 'l', name: 'L', shuffle, tracks })
const choice = { kind: 'profile', id: 'p', name: 'P' }
const profile = (lists) =>
  Object.fromEntries(Object.entries(lists).map(([key, tracks]) => [key, situation(tracks)]))
const sceneAudio = { enabled: true, rev: 1, volume: 1, now: { id: 'track:calm', status: 'ready', url: '/x', loop: true, fade: 1, source: 'scene' } }
const gap = { enabled: true, rev: 1, volume: 1, now: null, silenced: false }

test('fill mode plays own music only where the adventure has none', () => {
  const active = { mode: 'fill', source: choice, situations: profile({ explore: [track('a')] }) }

  assert.equal(playlistFor(active, sceneAudio, false), null)
  assert.equal(playlistFor(active, gap, false).situation, 'explore')
  assert.equal(playlistFor(active, null, false).situation, 'explore')
})

test('own mode replaces scene tracks but never script tracks or script silence', () => {
  const active = { mode: 'own', source: choice, situations: profile({ explore: [track('a')] }) }
  const script = { ...sceneAudio, now: { ...sceneAudio.now, source: 'script' } }
  const silenced = { ...gap, silenced: true }

  assert.equal(playlistFor(active, sceneAudio, false).situation, 'explore')
  assert.equal(playlistFor(active, script, false), null)
  assert.equal(playlistFor(active, silenced, false), null)
})

test('an own combat playlist plays in fights, else exploring goes on', () => {
  const withCombat = { mode: 'fill', source: choice, situations: profile({ explore: [track('a')], combat: [track('b')] }) }
  const withoutCombat = { mode: 'fill', source: choice, situations: profile({ explore: [track('a')] }) }

  assert.equal(playlistFor(withCombat, sceneAudio, true).situation, 'combat')
  assert.equal(playlistFor(withoutCombat, gap, true).situation, 'explore')
  assert.equal(playlistFor(withoutCombat, sceneAudio, true), null)
})

test('adventure mode and a missing profile leave the adventure audio alone', () => {
  assert.equal(playlistFor({ mode: 'adventure', source: choice, situations: profile({ explore: [track('a')] }) }, gap, false), null)
  assert.equal(playlistFor({ mode: 'fill', source: null, situations: {} }, gap, false), null)
  assert.equal(playlistFor(null, gap, false), null)
})

test('a playlist is given up once all of its tracks, or three in a row, failed', () => {
  assert.equal(shouldGiveUp(0, 1), false)
  assert.equal(shouldGiveUp(1, 1), true)
  assert.equal(shouldGiveUp(1, 2), false)
  assert.equal(shouldGiveUp(2, 2), true)
  assert.equal(shouldGiveUp(2, 50), false)
  assert.equal(shouldGiveUp(3, 50), true)
})

test('a given-up playlist leaves its situation to the next music in line', () => {
  const active = { mode: 'own', source: choice, situations: profile({ explore: [track('a')], combat: [track('b')] }) }

  assert.equal(playlistFor(active, sceneAudio, true, { combat: true }).situation, 'explore')
  assert.equal(playlistFor(active, sceneAudio, false, { combat: true }).situation, 'explore')
  assert.equal(playlistFor(active, sceneAudio, false, { explore: true }), null)
})

test('a new shuffled round never starts with the track just played', () => {
  for (let seed = 0; seed < 50; seed += 1) {
    const order = shuffled(['a', 'b', 'c'], 'a', () => ((seed * 7919) % 100) / 100)
    assert.notEqual(order[0], 'a')
    assert.deepEqual([...order].sort(), ['a', 'b', 'c'])
  }
})

test('the cursor walks the playlist in order and wraps around', () => {
  const tracks = [track('a'), track('b')]
  const cursor = new PlaylistCursor()

  const first = cursor.current(tracks, false).id
  cursor.advance(false)
  const second = cursor.current(tracks, false).id
  cursor.advance(false)
  const third = cursor.current(tracks, false).id

  assert.deepEqual([first, second, third], ['a', 'b', 'a'])
})

test('a changed playlist starts from its beginning', () => {
  const cursor = new PlaylistCursor()
  cursor.current([track('a'), track('b')], false)
  cursor.advance(false)

  assert.equal(cursor.current([track('c'), track('d')], false).id, 'c')
})

test('displayed URLs hide credentials', async () => {
  const { maskTrackUrl } = await import(tempFile.href)
  const masked = maskTrackUrl('https://bob:pw@nd.example/rest/stream?id=42&u=bob&t=abc&s=salt')

  assert.equal(masked, 'https://***@nd.example/rest/stream?id=42&u=***&t=***&s=***')
})
