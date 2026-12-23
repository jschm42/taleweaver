import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync, readdirSync, existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import ts from 'typescript'

const tempFiles = []

async function loadTs(relativePath) {
  const source = readFileSync(new URL(relativePath, import.meta.url), 'utf8')
  const js = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  const temp = new URL(`./__temp_help_${tempFiles.length}.mjs`, import.meta.url)
  writeFileSync(temp, js)
  tempFiles.push(temp)
  return import(temp.href)
}

after(() => {
  for (const file of tempFiles) {
    try {
      unlinkSync(file)
    } catch {
      // best-effort cleanup
    }
  }
})

const { renderMarkdown, renderInline, slugifyHeading } = await loadTs('../src/utils/markdown.ts')
const { parseHelpDocument, searchHelp, plainText, splitFrontmatter } = await loadTs('../src/help/parseHelp.ts')
const { activeHelpContexts, HELP_CONTEXTS } = await loadTs('../src/help/helpContext.ts')

const HELP_DIR = fileURLToPath(new URL('../src/content/help/', import.meta.url))
const PUBLIC_HELP_DIR = fileURLToPath(new URL('../public/help/', import.meta.url))

function loadHelpArticles() {
  return readdirSync(HELP_DIR)
    .filter((name) => name.endsWith('.md'))
    .sort()
    .map((name) => parseHelpDocument(readFileSync(`${HELP_DIR}${name}`, 'utf8'), name))
}

test('markdown renderer extracts a table of contents and stable heading ids', () => {
  const result = renderMarkdown('## First steps\n\nText.\n\n### First steps\n\nMore.\n\n## Ceiling `code`')
  assert.deepEqual(
    result.headings.map((heading) => heading.id),
    ['first-steps', 'first-steps-2', 'ceiling-code'],
  )
  assert.match(result.html, /<h2 id="first-steps" class="tw-md-heading tw-md-h2">First steps<\/h2>/)
  assert.match(result.html, /<h2 id="ceiling-code"[^>]*>Ceiling <code>code<\/code><\/h2>/)
})

test('markdown renderer handles frontmatter, tables, notes, images and help links', () => {
  const markdown = [
    '---',
    'slug: demo',
    'title: Demo',
    '---',
    '## Rules',
    '',
    '| Command | Effect |',
    '| --- | --- |',
    '| `/talent <a> \\| <b>` | Uses a talent |',
    '',
    '> **Tip:** read this.',
    '',
    '![The screen](/help/gameplay.jpg)',
    '',
    'See [Combat](help:combat#loot).',
  ].join('\n')
  const result = renderMarkdown(markdown)
  assert.ok(!result.html.includes('slug: demo'), 'frontmatter is stripped')
  assert.match(result.html, /<div class="tw-md-table">/)
  assert.match(result.html, /Uses a talent/)
  assert.match(result.html, /<blockquote class="tw-md-note">/)
  assert.match(result.html, /<figure class="tw-md-figure"><img[^>]+src="\/help\/gameplay.jpg"/)
  assert.match(result.html, /data-help-topic="combat#loot"/)
  assert.match(result.html, /<figcaption>The screen<\/figcaption>/)
})

test('inline renderer escapes HTML and rejects unsafe URLs', () => {
  assert.equal(renderInline('<script>alert(1)</script>'), '&lt;script&gt;alert(1)&lt;/script&gt;')
  assert.equal(renderInline('[x](javascript:alert(1))'), '[x](javascript:alert(1))')
  assert.equal(renderInline('**bold** and *italic*'), '<strong>bold</strong> and <em>italic</em>')
  assert.equal(slugifyHeading('A `code` Heading!'), 'a-code-heading')
})

test('frontmatter parser reads lists, scalars and keeps the body', () => {
  const parsed = parseHelpDocument(
    '---\nslug: demo\ntitle: Demo\ncategory: Playing\norder: 20\nsummary: Short\ncontexts: [game, combat]\nrelated: [playing]\n---\n## Body\n',
  )
  assert.equal(parsed.meta.slug, 'demo')
  assert.equal(parsed.meta.order, 20)
  assert.deepEqual(parsed.meta.contexts, ['game', 'combat'])
  assert.deepEqual(parsed.meta.related, ['playing'])
  assert.match(parsed.body, /## Body/)
  assert.throws(() => parseHelpDocument('---\nslug: x\n---\nbody', 'broken'), /slug and a title/)
  assert.deepEqual(splitFrontmatter('no frontmatter').fields, {})
})

test('search ranks title matches above body-only matches', () => {
  const entries = [
    { slug: 'combat', title: 'Combat', category: 'Combat', summary: 'Fights', text: 'attack dice' },
    { slug: 'other', title: 'Other', category: 'Playing', summary: 'Misc', text: 'a mention of combat' },
  ]
  const hits = searchHelp(entries, 'combat')
  assert.equal(hits[0].slug, 'combat')
  assert.equal(searchHelp(entries, '   ').length, 0)
  assert.equal(plainText('**Bold** [link](help:x) `code`'), 'Bold link code')
})

test('active help contexts follow game state', () => {
  assert.deepEqual(activeHelpContexts({ combat: true, agentActive: true, dialogue: true }), [
    'combat',
    'auto-play',
    'dialogue',
  ])
  assert.deepEqual(activeHelpContexts({}), [])
})

test('every help article has valid frontmatter, links, contexts and images', () => {
  const articles = loadHelpArticles()
  assert.ok(articles.length >= 8, 'the guide covers the core topics')
  const slugs = new Set(articles.map((article) => article.meta.slug))
  assert.equal(slugs.size, articles.length, 'slugs are unique')
  const contextIds = new Set(HELP_CONTEXTS.map((context) => context.id))

  for (const { meta, body } of articles) {
    assert.ok(meta.summary.length > 10, `${meta.slug} has a summary`)
    assert.ok(meta.order > 0, `${meta.slug} has an order`)
    for (const tag of meta.contexts) {
      assert.ok(contextIds.has(tag), `${meta.slug}: unknown context "${tag}"`)
    }
    for (const related of meta.related) {
      assert.ok(slugs.has(related), `${meta.slug}: unknown related article "${related}"`)
    }
    assert.ok(renderMarkdown(body).headings.length > 0, `${meta.slug} has sections`)
    for (const match of body.matchAll(/\]\(help:([a-z0-9-]+)/g)) {
      assert.ok(slugs.has(match[1]), `${meta.slug}: unknown help link "${match[1]}"`)
    }
    for (const match of body.matchAll(/!\[[^\]]*\]\(([^)]+)\)/g)) {
      const imagePath = match[1]
      assert.match(imagePath, /^\/help\//, `${meta.slug}: screenshots come from /help/`)
      const file = resolve(PUBLIC_HELP_DIR, imagePath.slice('/help/'.length))
      assert.ok(existsSync(file), `${meta.slug}: missing screenshot ${imagePath}`)
    }
  }

  for (const slug of ['getting-started', 'combat', 'auto-play', 'talewyrd', 'settings-and-models', 'faq']) {
    assert.ok(slugs.has(slug), `expected article "${slug}"`)
  }
})
