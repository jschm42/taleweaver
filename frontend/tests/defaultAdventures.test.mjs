import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/store/defaultAdventures.ts', import.meta.url), 'utf8')
  .replace(/^import .*$/gm, '')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText.replace('export function', 'function')

function load(user, importDefaults) {
  const authState = { user }
  const build = new Function('api', 'authState', 'console', `${js}; return ensureDefaultAdventures`)
  return { authState, ensure: build({ importDefaults }, authState, { error() {} }) }
}

test('portal and setup assistant share one download, and it happens once', async () => {
  let calls = 0
  const { ensure } = load({ id: 'u1', has_imported_defaults: false }, async () => {
    calls += 1
    return { status: 'success' }
  })
  assert.deepEqual(await Promise.all([ensure(), ensure()]), [true, true])
  assert.equal(await ensure(), false)
  assert.equal(calls, 1)
})

test('a failed download is tried again on the next call', async () => {
  const answers = [() => { throw new Error('timeout') }, () => ({ status: 'unavailable' }), () => ({ status: 'success' })]
  const { ensure } = load({ id: 'u1', has_imported_defaults: false }, async () => answers.shift()())
  assert.equal(await ensure(), false)
  assert.equal(await ensure(), false)
  assert.equal(await ensure(), true)
})

test('nothing is loaded without a user or for a user who has the defaults', async () => {
  const fail = () => assert.fail('must not be called')
  assert.equal(await load(null, fail).ensure(), false)
  assert.equal(await load({ id: 'u1', has_imported_defaults: true }, fail).ensure(), false)
})
