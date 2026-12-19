import test from 'node:test'
import assert from 'node:assert/strict'
import { parseBanterDisplay } from '../src/utils/banterDisplay.ts'

test('extracts leading and inline emotion tags while cleaning display text', () => {
  const result = parseBanterDisplay('[amused] Bold move! [chuckles] Let us see how it holds.')
  assert.deepEqual(result.tags, ['amused', 'chuckles'])
  assert.equal(result.text, 'Bold move! Let us see how it holds.')
})

test('preserves plain banter without tags', () => {
  const result = parseBanterDisplay('Shuffle well. Fate loves a bold hand.')
  assert.deepEqual(result.tags, [])
  assert.equal(result.text, 'Shuffle well. Fate loves a bold hand.')
})

test('deduplicates repeated tags case-insensitively', () => {
  const result = parseBanterDisplay('[Whispers] Wait... [whispers] not yet.')
  assert.deepEqual(result.tags, ['whispers'])
  assert.equal(result.text, 'Wait... not yet.')
})
