import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/store/auth.ts', import.meta.url), 'utf8')
  .replace("import { apiFetch } from '@/services/http'", 'const apiFetch = () => { throw new Error("no network") }')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText

let loads = 0

function fakeStorage(data) {
  return {
    getItem: (key) => data[key] ?? null,
    setItem: (key, value) => { data[key] = value },
    removeItem: (key) => { delete data[key] },
  }
}

/** The auth store as a page load creates it: `local` is shared by all tabs, `tab` belongs to one. */
async function openTab(local, tab = {}) {
  globalThis.localStorage = fakeStorage(local)
  globalThis.sessionStorage = fakeStorage(tab)
  const file = new URL(`./__temp_auth_${loads++}.mjs`, import.meta.url)
  writeFileSync(file, js)
  try {
    return await import(file.href)
  } finally {
    unlinkSync(file)
  }
}

test('only a remembered sign-in survives closing the browser', async () => {
  const local = {}
  ;(await openTab(local)).setToken('remembered', true)
  assert.equal((await openTab(local)).authState.token, 'remembered')

  ;(await openTab(local)).setToken('tab-only', false)
  assert.equal((await openTab(local)).authState.token, null)
})

test('a replaced token stays where the sign-in was kept', async () => {
  const local = { access_token: 'old' }
  ;(await openTab(local)).setToken('new')
  assert.equal(local.access_token, 'new')

  const tab = { access_token: 'old' }
  const otherLocal = {}
  ;(await openTab(otherLocal, tab)).setToken('new')
  assert.deepEqual([tab.access_token, otherLocal.access_token], ['new', undefined])
})

test('a tab with an expired token does not end a newer remembered sign-in', async () => {
  const local = { access_token: 'fresh' }
  const tab = { access_token: 'expired' }
  ;(await openTab(local, tab)).clearRejectedAuth()
  assert.equal((await openTab(local, tab)).authState.token, 'fresh')

  ;(await openTab(local, tab)).clearRejectedAuth()
  assert.equal(local.access_token, undefined)
})
