import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const temp = new URL('./__temp_aiNoticeStore.mjs', import.meta.url)
after(() => { try { unlinkSync(temp) } catch { /* best-effort cleanup */ } })

const read = (path) => readFileSync(new URL(`../src/${path}`, import.meta.url), 'utf8')
writeFileSync(temp, ts.transpileModule(read('store/aiNotice.ts'), {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText)

/** A fresh module per call: like a page reload, only the storage survives. */
let visit = 0
const loadStore = () => import(`${temp.href}?visit=${++visit}`)

function useStorage(data = {}) {
  globalThis.localStorage = {
    getItem: (key) => data[key] ?? null,
    setItem: (key, value) => { data[key] = value },
  }
}

test('the notice is confirmed once per user and stays confirmed after a reload', async () => {
  useStorage()
  const store = await loadStore()
  assert.equal(store.isAiNoticeConfirmed('u1'), false)
  store.confirmAiNotice('u1')
  assert.equal(store.isAiNoticeConfirmed('u1'), true)
  assert.equal(store.isAiNoticeConfirmed('u2'), false)
  assert.equal((await loadStore()).isAiNoticeConfirmed('u1'), true)
})

test('without browser storage the notice shows on every visit but does not block the game', async () => {
  const denied = () => { throw new Error('denied') }
  globalThis.localStorage = { getItem: denied, setItem: denied }
  const store = await loadStore()
  assert.equal(store.isAiNoticeConfirmed('u1'), false)
  store.confirmAiNotice('u1')
  assert.equal(store.isAiNoticeConfirmed('u1'), true)
  assert.equal((await loadStore()).isAiNoticeConfirmed('u1'), false)
})

test('the game route opens through the notice', () => {
  const route = read('router/index.ts').match(/name: 'game',\s+component: [^\n]+/)[0]
  assert.match(route, /GameEntryView\.vue/)
  assert.match(read('views/GameEntryView.vue'), /<GameView v-if="isAiNoticeConfirmed\(userId\)"/)
})
