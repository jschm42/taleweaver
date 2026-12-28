import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'

const read = (path) => readFileSync(new URL(`../src/${path}`, import.meta.url), 'utf8')

test('the login slideshow lists exactly the pictures in the folder', () => {
  const listed = [...read('constants/authBackgrounds.ts').matchAll(/^ {2}'([^']+)',$/gm)].map((match) => match[1])
  const stored = readdirSync(new URL('../public/assets/background/', import.meta.url))

  assert.deepEqual(listed.sort(), stored.sort())
})

test('pages with the slideshow say that its pictures are AI-generated', () => {
  assert.match(read('components/auth/AuthFooter.vue'), /background images are AI-generated/)
  for (const view of ['LoginView', 'RegisterView']) {
    const source = read(`views/${view}.vue`)
    assert.match(source, /:images="AUTH_BACKGROUNDS"/)
    assert.match(source, /<AuthFooter \/>/)
  }
})
