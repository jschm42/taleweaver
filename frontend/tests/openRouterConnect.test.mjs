import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import {
  callbackUrlFor, costLabel, forgetConnect, readConnect, rememberConnect, setInUse,
} from '../src/utils/openRouterConnect.ts'

const store = new Map()
Object.defineProperty(globalThis, 'localStorage', {
  configurable: true,
  value: {
    getItem: (key) => store.get(key) ?? null,
    setItem: (key, value) => store.set(key, value),
    removeItem: (key) => store.delete(key),
  },
})
beforeEach(() => store.clear())

test('OpenRouter returns to public https sites and to this computer only', () => {
  const url = (address, base) => callbackUrlFor(new URL(address), base)
  assert.equal(url('http://localhost:8000/admin'), 'http://localhost:8000/openrouter/callback')
  assert.equal(url('https://tales.example/'), 'https://tales.example/openrouter/callback')
  assert.equal(url('https://tales.example/', '/tw'), 'https://tales.example/tw/openrouter/callback')
  assert.equal(url('http://127.0.0.1:8000/'), 'http://127.0.0.1:8000/openrouter/callback')
  assert.equal(url('https://localhost:5173/'), 'https://localhost:5173/openrouter/callback')
  for (const address of [
    'https://192.168.178.57:5173/', 'https://192.168.178.57/', 'http://192.168.0.10:8000/', 'https://[fd00::1]/',
    'https://taleweaver:5173/', 'https://nas.local/', 'https://pc.fritz.box/', 'http://tales.example/',
    'https://tales.example:8443/',
  ]) {
    assert.equal(url(address), null, address)
  }
})

test('a started sign-in is remembered until it is used', () => {
  rememberConnect({ flow: 'token', origin: 'admin' })
  assert.deepEqual(readConnect(), { flow: 'token', origin: 'admin' })
  forgetConnect()
  assert.equal(readConnect(), null)
})

test('broken stored data counts as no sign-in', () => {
  store.set('openrouter_connect', '{broken')
  assert.equal(readConnect(), null)
  store.set('openrouter_connect', '{"origin":"admin"}')
  assert.equal(readConnect(), null)
})

const SET = {
  id: 'balanced', title: 'Balanced', description: '', recommended: true, cost_per_100_turns: 2.4,
  models: [{ role: 'fast', id: 'a/fast', name: 'Fast' }, { role: 'story', id: 'a/story', name: 'Story' }],
}
const IN_USE = {
  small_model: 'a/fast', small_model_provider: 'openrouter', complex_model: 'a/story', complex_model_provider: 'openrouter',
}

test('recognizes the set in use', () => {
  assert.equal(setInUse([SET], IN_USE), SET)
  assert.equal(setInUse([SET], { ...IN_USE, complex_model: 'b/other' }), null)
  assert.equal(setInUse([SET], { ...IN_USE, small_model_provider: 'google' }), null)
})

test('shows a price only when it is known', () => {
  assert.equal(costLabel(SET), 'About $2.40 per 100 turns, without images.')
  assert.equal(costLabel({ ...SET, cost_per_100_turns: null }), '')
})
