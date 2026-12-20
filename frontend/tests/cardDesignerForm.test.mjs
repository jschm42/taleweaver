import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const tempFiles = []
after(() => tempFiles.forEach((file) => unlinkSync(file)))

async function load(name) {
  const source = readFileSync(new URL(`../src/utils/${name}.ts`, import.meta.url), 'utf8')
  const js = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  const file = new URL(`./__temp_${name}.mjs`, import.meta.url)
  writeFileSync(file, js)
  tempFiles.push(file)
  return import(file.href)
}

const { cardToForm, draftFields, emptyCardForm, formToPayload } = await load('cardDesignerForm')
const { isLicenseUrl, licenseUrlFor } = await load('licensePresets')

test('a new card starts with the credits from the profile', () => {
  const form = emptyCardForm({ author: 'jane', copyright: '(c) Jane', license: 'CC0 1.0' })
  const payload = formToPayload({ ...form, name: ' Wisp ' })
  assert.equal(payload.name, 'Wisp')
  assert.equal(payload.author, 'jane')
  assert.equal(payload.copyright, '(c) Jane')
  assert.equal(payload.license, 'CC0 1.0')
  assert.equal(payload.license_url, null)
})

test('the payload only keeps values that fit the card kind', () => {
  const form = { ...emptyCardForm(), name: 'X', might: 5, endurance: 0, duration: 4 }
  assert.deepEqual(
    ['FIGHTER', 'TRICK', 'SEAL'].map((kind) => {
      const { might, endurance, duration } = formToPayload({ ...form, kind })
      return [might, endurance, duration]
    }),
    [[5, 1, null], [0, 0, null], [0, 0, 4]],
  )
})

test('a card survives the round trip and an AI draft leaves the credits alone', () => {
  const def = {
    id: 'WISP', set_id: 'HARBOR', name: 'Wisp', kind: 'SEAL', cost: 1, dice_price: { count: 2, die_min: null, die_exact: 6 }, might: 0, endurance: 0,
    duration: null, keywords: ['LUCKY'], abilities: [], flavor: 'Gone.', rarity: 'RARE',
    author: 'jane', copyright: null, license: 'MIT', license_url: null, version: '2.0',
    image_style: null, image_prompt: 'mist',
  }
  assert.deepEqual(formToPayload(cardToForm(def)), def)
  const fields = Object.keys(draftFields(def))
  for (const key of ['id', 'set_id', 'author', 'copyright', 'license', 'license_url', 'image_style']) {
    assert.ok(!fields.includes(key), key)
  }
})

test('the license URL follows presets and keeps a typed URL', () => {
  const ccBy = licenseUrlFor('CC BY 4.0', '')
  assert.match(ccBy, /licenses\/by\/4\.0/)
  assert.equal(licenseUrlFor('My license', ccBy), '')
  assert.equal(licenseUrlFor('My license', 'https://example.org/l'), 'https://example.org/l')
  assert.ok(isLicenseUrl('') && isLicenseUrl('https://example.org'))
  assert.ok(!isLicenseUrl('javascript:alert(1)'))
})
