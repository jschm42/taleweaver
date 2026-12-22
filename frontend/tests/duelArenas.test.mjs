import { test, after, beforeEach } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import { nextTick, reactive, ref } from 'vue'
import ts from 'typescript'

const compile = (source) =>
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
const read = (path) => readFileSync(new URL(`../src/${path}.ts`, import.meta.url), 'utf8')

const queue = new URL('./__temp_arenaMusicQueue.mjs', import.meta.url)
writeFileSync(queue, compile(read('services/playerMusicQueue')))
after(() => unlinkSync(queue))

/** Compiles a source file with the given imports taken from `globalThis.arenaStubs`. */
async function load(path, stubs) {
  const file = new URL(`./__temp_${path.split('/').pop()}.mjs`, import.meta.url)
  const pattern = new RegExp(`import \\{ (${stubs.join('|')}) \\} from .*`, 'g')
  const source = read(path)
    .replace(pattern, 'const { $1 } = globalThis.arenaStubs')
    .replace("'@/services/playerMusicQueue'", "'./__temp_arenaMusicQueue.mjs'")
  writeFileSync(file, compile(source))
  after(() => unlinkSync(file))
  return import(file.href)
}

const server = {}
const player = {}
globalThis.arenaStubs = {
  cardArenasService: {
    list: async () => server.arenas,
    listDefaults: async () => [],
    remove: async (id) => server.removed.push(id),
  },
  useToast: () => ({
    error: (message) => server.errors.push(message),
    warn: (message) => server.errors.push(message),
  }),
  useGameAudio: (audio, options) => Object.assign(player, { audio, ended: options.onTrackEnded }),
  getImageUrl: (url) => `http://host${url}`,
}
const { useDuelArenas } = await load('composables/useDuelArenas', ['useToast', 'cardArenasService'])
const { useArenaMusic } = await load('composables/useArenaMusic', ['useToast', 'useGameAudio'])
const { arenaFloor } = await load('utils/arenaFloor', ['getImageUrl'])

beforeEach(() => {
  server.arenas = [{ id: 'harbor' }, { id: 'crypt' }]
  server.errors = []
  server.removed = []
})

const track = (id) => ({ id, title: id, url: `/${id}.mp3` })
const music = (ids) => ({ kind: 'playlist', id: 'list', name: 'Drums', shuffle: false, tracks: ids.map(track) })
const playing = () => player.audio.value?.now?.url ?? null

test('the remembered arena is chosen; a deleted or unknown one gives the plain design', async () => {
  const arenaId = ref('crypt')
  const state = useDuelArenas({ arenaId })
  await state.load()
  assert.equal(state.chosen.value.id, 'crypt')
  await state.remove(state.chosen.value)
  assert.deepEqual(server.removed, ['crypt'])
  assert.equal(state.chosen.value, null)
  assert.equal(arenaId.value, '')
  arenaId.value = 'gone'
  assert.equal(state.chosen.value, null)
})

test('a saved arena replaces its old version and is chosen', async () => {
  const state = useDuelArenas({ arenaId: ref('') })
  await state.load()
  state.saved({ id: 'harbor', name: 'Pier' })
  state.saved({ id: 'new' })
  assert.deepEqual(state.arenas.value.map((arena) => arena.id), ['harbor', 'crypt', 'new'])
  assert.equal(state.arenas.value[0].name, 'Pier')
  assert.equal(state.chosen.value.id, 'new')
})

test('a playlist moves on, starts over, and a renewed link does not restart it', async () => {
  const duel = reactive({ arena: { id: 'harbor', music: music(['a', 'b']) } })
  useArenaMusic(() => duel.arena)
  assert.equal(playing(), '/a.mp3')
  assert.equal(player.audio.value.now.loop, false)
  const renewed = { ...music([]), tracks: [{ id: 'a', title: 'a', url: '/a.mp3?new' }] }
  duel.arena = { id: 'harbor', music: renewed }
  await nextTick()
  assert.equal(playing(), '/a.mp3')
  player.ended('/a.mp3', 'ended')
  assert.equal(playing(), '/b.mp3')
  player.ended('/b.mp3', 'ended')
  assert.equal(playing(), '/a.mp3')
})

test('a single track loops, broken music goes silent with one message, no arena is silent', async () => {
  const duel = reactive({ arena: { id: 'harbor', music: music(['a']) } })
  useArenaMusic(() => duel.arena)
  assert.equal(player.audio.value.now.loop, true)
  player.ended('/a.mp3', 'error')
  assert.equal(playing(), null)
  assert.equal(server.errors.length, 1)
  duel.arena = null
  await nextTick()
  assert.equal(playing(), null)
})

test('a background is laid over the floor as a quoted url', () => {
  assert.deepEqual(arenaFloor(null), { class: 'tw-duel-floor', style: {} })
  assert.equal(arenaFloor('/data/a b.png').style['--duel-image'], 'url("http://host/data/a b.png")')
  assert.equal(arenaFloor('data:image/webp;base64,AA==').style['--duel-image'], 'url("data:image/webp;base64,AA==")')
})
