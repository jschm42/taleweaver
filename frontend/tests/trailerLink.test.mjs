import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { loadSfc } from './helpers/loadSfc.mjs'
import { isTrailerUrl } from '../src/utils/trailerLink.ts'

const WATCH = 'https://www.youtube.com/watch?v=S7-gSF_bVRM'

test('accepts YouTube videos and an empty field', () => {
  for (const url of [
    '',
    WATCH,
    ' https://youtu.be/S7-gSF_bVRM?si=abc ',
    'https://m.youtube.com/watch?list=PL1&v=S7-gSF_bVRM',
    'https://www.youtube.com/shorts/S7-gSF_bVRM',
  ]) {
    assert.equal(isTrailerUrl(url), true, url)
  }
})

test('refuses other addresses', () => {
  for (const url of [
    'javascript:alert(1)',
    'youtu.be/S7-gSF_bVRM',
    'https://example.com/watch?v=S7-gSF_bVRM',
    'https://youtube.com.example.com/watch?v=S7-gSF_bVRM',
    'https://www.youtube.com/@channel',
    'https://youtu.be/short',
  ]) {
    assert.equal(isTrailerUrl(url), false, url)
  }
})

test('the Trailer button opens YouTube in a new tab', async () => {
  const TrailerLink = await loadSfc('../src/components/portal/TrailerLink.vue', import.meta.url)
  const html = await renderToString(createSSRApp(TrailerLink, { url: WATCH, title: 'Alderford' }))
  assert.ok(html.includes(`href="${WATCH}"`), html)
  assert.ok(html.includes('target="_blank"') && html.includes('rel="noopener noreferrer"'), html)
})
