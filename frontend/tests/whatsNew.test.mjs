import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const temps = []
after(() => temps.forEach((file) => { try { unlinkSync(file) } catch { /* best-effort cleanup */ } }))

function build(path, name, replacements = {}) {
  let source = readFileSync(new URL(`../src/${path}`, import.meta.url), 'utf8')
  for (const [from, to] of Object.entries(replacements)) source = source.replace(from, to)
  const js = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  const file = new URL(`./__temp_${name}.mjs`, import.meta.url)
  writeFileSync(file, js)
  temps.push(file)
  return file.href
}

const { WHATS_NEW } = await import(build('constants/whatsNew.ts', 'whatsNewNotes'))
const store = await import(
  build('store/whatsNew.ts', 'whatsNewStore', { '@/constants/whatsNew': './__temp_whatsNewNotes.mjs' })
)

function useStorage(data = {}) {
  globalThis.localStorage = {
    getItem: (key) => data[key] ?? null,
    setItem: (key, value) => { data[key] = value },
  }
  return data
}

test('note ids are unique and every note has points', () => {
  assert.equal(new Set(WHATS_NEW.map((entry) => entry.id)).size, WHATS_NEW.length)
  assert.ok(WHATS_NEW.every((entry) => entry.title && entry.version && entry.points.length))
})

test('a note is unread until it was seen, per user', () => {
  useStorage()
  store.loadWhatsNew('u1')
  assert.equal(store.hasUnreadNews.value, true)
  store.markNewsSeen('u1')
  store.loadWhatsNew('u1')
  assert.equal(store.hasUnreadNews.value, false)
  store.loadWhatsNew('u2')
  assert.equal(store.hasUnreadNews.value, true)
})

test('an older seen note leaves the newest one unread', () => {
  useStorage({ 'taleweaver_whats_new_seen:u1': 'some-older-note' })
  store.loadWhatsNew('u1')
  assert.equal(store.hasUnreadNews.value, true)
})

test('without browser storage the dialog does not open on every visit', () => {
  globalThis.localStorage = { getItem: () => { throw new Error('denied') }, setItem: () => { throw new Error('denied') } }
  store.loadWhatsNew('u1')
  assert.equal(store.hasUnreadNews.value, false)
  assert.doesNotThrow(() => store.markNewsSeen('u1'))
})
