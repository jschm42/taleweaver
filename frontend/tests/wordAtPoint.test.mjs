import assert from 'node:assert/strict'
import test from 'node:test'
import { extractSentenceAtOffset, extractWordAtOffset } from '../src/utils/wordAtPoint.ts'

test('extractWordAtOffset segments spaced languages accurately', () => {
  const spanish = 'Toma la espada brillante.'
  assert.equal(extractWordAtOffset(spanish, 0, 'es'), 'Toma')
  assert.equal(extractWordAtOffset(spanish, 9, 'es'), 'espada')
  assert.equal(extractWordAtOffset(spanish, 18, 'es'), 'brillante')
})

test('extractWordAtOffset segments languages without spaces via Intl.Segmenter', () => {
  const japanese = '猫が庭で寝ています。'
  const word = extractWordAtOffset(japanese, 2, 'ja')
  assert.equal(word, '庭')
})

test('extractSentenceAtOffset returns the surrounding sentence for long passages', () => {
  const longText = `${'First sentence is quite long. '.repeat(20)}Target sentence here! Tail sentence.`
  const targetIdx = longText.indexOf('Target')
  const sentence = extractSentenceAtOffset(longText, targetIdx, 'en')
  assert.equal(sentence, 'Target sentence here!')
})
