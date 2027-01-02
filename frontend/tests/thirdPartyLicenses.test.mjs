import test from 'node:test'
import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'
import { collectLicenses } from '../vite-plugins/thirdPartyLicenses.ts'

const root = fileURLToPath(new URL('../', import.meta.url))

test('the license file covers packages, fonts and packages without their own text', () => {
  const text = collectLicenses(root)

  assert.match(text, /\nvue \d/)
  assert.match(text, /\n@fontsource\/creepster \d/)
  assert.match(text, /\nFont: CINZEL\n/)
  assert.match(text, /Guillaume Chau/)
})

test('development tools are left out', () => {
  assert.doesNotMatch(collectLicenses(root), /\neslint \d/)
})
