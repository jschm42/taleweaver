import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/utils/whatsNewMarkdown.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_whatsNewMarkdown.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })
const { renderWhatsNewMarkdown } = await import(tempFile.href)

test('renders headings, formatting, bullet lists, and horizontal rules', () => {
  const html = renderWhatsNewMarkdown([
    '### New Release',
    '',
    'This adds **bold**, *italic*, and `code`.',
    '',
    '- First item',
    '- Second item',
    '',
    '---',
  ].join('\n'))

  assert.match(html, /<h3[^>]*>New Release<\/h3>/)
  assert.match(html, /<strong[^>]*>bold<\/strong>/)
  assert.match(html, /<em[^>]*>italic<\/em>/)
  assert.match(html, /<code[^>]*>code<\/code>/)
  assert.match(html, /<ul[^>]*>/)
  assert.match(html, /<li>First item<\/li>/)
  assert.match(html, /<li>Second item<\/li>/)
  assert.match(html, /<hr /)
})

test('renders internal app links and safe external links', () => {
  const html = renderWhatsNewMarkdown(
    'Try [My Cards](/cards) or [Docs](https://example.com/docs).',
  )
  assert.match(html, /href="\/cards" data-tw-internal-link="true"/)
  assert.match(html, /href="https:\/\/example\.com\/docs" target="_blank" rel="noopener noreferrer"/)
})

test('escapes raw html and neutralizes unsafe link schemes', () => {
  const html = renderWhatsNewMarkdown(
    '<script>alert(1)</script> [Bad](javascript:alert(2)) [Proto](//evil.example)',
  )
  assert.doesNotMatch(html, /<script>/)
  assert.match(html, /&lt;script&gt;alert\(1\)&lt;\/script&gt;/)
  assert.doesNotMatch(html, /href="javascript:/)
  assert.doesNotMatch(html, /href="\/\/evil\.example/)
  assert.match(html, />?Bad/)
  assert.match(html, />?Proto/)
})
