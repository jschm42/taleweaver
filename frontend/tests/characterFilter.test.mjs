import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/components/characters/characterFilter.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_characterFilter.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })
const { filterCharacters, libraryTags, shortBio } = await import(tempFile.href)

const hope = { sheet: { name: 'Hope', tags: ['witch', 'mage'] } }
const hera = { sheet: { name: 'Hera', tags: ['Witch', 'human'] } }
const tom = { sheet: { name: 'Tom', tags: ['ogre'] } }

test('the name filter matches a part of the name, ignoring case', () => {
  assert.deepEqual(filterCharacters([hope, hera, tom], { name: ' he', tags: [] }), [hera])
  assert.deepEqual(filterCharacters([hope, hera, tom], { name: '', tags: [] }), [hope, hera, tom])
})

test('a character must carry every chosen tag', () => {
  assert.deepEqual(filterCharacters([hope, hera, tom], { name: '', tags: ['witch'] }), [hope, hera])
  assert.deepEqual(filterCharacters([hope, hera, tom], { name: '', tags: ['witch', 'human'] }), [hera])
  assert.deepEqual(filterCharacters([hope, hera, tom], { name: 'ho', tags: ['ogre'] }), [])
})

test('library tags are listed once and sorted', () => {
  assert.deepEqual(libraryTags([hope, tom, { sheet: { name: 'X', tags: ['mage'] } }]), ['mage', 'ogre', 'witch'])
})

test('the bio prefers the backstory and is cut at a word', () => {
  const long = { sheet: { teaser: 'Short.', description: 'word '.repeat(100) } }
  const bio = shortBio(long, 50)
  assert.ok(bio.length <= 51)
  assert.ok(bio.endsWith('word…'))
  assert.equal(shortBio({ sheet: { teaser: 'Only a  teaser.' } }), 'Only a teaser.')
  assert.equal(shortBio({ sheet: {} }), '')
})
