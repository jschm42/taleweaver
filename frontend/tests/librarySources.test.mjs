import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/utils/librarySources.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_librarySources.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* already removed */ } })
const { pickSourceId, ownSourceLocalId } = await import(tempFile.href)

const AVAILABLE = ['official', 'server:club', 'user:mine']

test('the current pick wins while it still exists', () => {
  assert.equal(pickSourceId(['user:mine', 'server:club', 'official'], AVAILABLE), 'user:mine')
})

test('a removed source falls back to the stored pick, then the default', () => {
  assert.equal(pickSourceId(['user:gone', 'server:club', 'official'], AVAILABLE), 'server:club')
  assert.equal(pickSourceId(['user:gone', '', 'official'], AVAILABLE), 'official')
})

test('without a usable candidate the first source is used, without sources the default', () => {
  assert.equal(pickSourceId(['', null, 'server:hidden'], AVAILABLE), 'official')
  assert.equal(pickSourceId(['official'], []), '')
})

test('own source ids lose their kind prefix', () => {
  assert.equal(ownSourceLocalId('user:abc'), 'abc')
  assert.equal(ownSourceLocalId('abc'), 'abc')
})
