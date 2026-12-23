/**
 * Parsing and search for player help articles. Pure module (no Vite glob, no Vue) so Node tests
 * can exercise it directly.
 */

export interface HelpFrontmatter {
  slug: string
  title: string
  category: string
  order: number
  summary: string
  contexts: string[]
  related: string[]
}

export interface ParsedHelpDocument {
  meta: HelpFrontmatter
  body: string
}

export interface HelpSearchEntry {
  slug: string
  title: string
  category: string
  summary: string
  text: string
}

export interface HelpSearchHit {
  slug: string
  score: number
}

function parseList(value: string): string[] {
  return value
    .trim()
    .replace(/^\[/, '')
    .replace(/\]$/, '')
    .split(',')
    .map((item) => item.trim().replace(/^['"]|['"]$/g, ''))
    .filter(Boolean)
}

function parseScalar(value: string): string {
  return value.trim().replace(/^['"]|['"]$/g, '')
}

/** Splits a raw markdown file with `---` frontmatter into raw fields and body. */
export function splitFrontmatter(raw: string): { fields: Record<string, string | string[]>; body: string } {
  const normalized = raw.replace(/\r\n/g, '\n')
  if (!normalized.startsWith('---\n')) {
    return { fields: {}, body: normalized }
  }
  const end = normalized.indexOf('\n---\n', 4)
  if (end === -1) {
    return { fields: {}, body: normalized }
  }
  const header = normalized.slice(4, end)
  const body = normalized.slice(end + 5)
  const fields: Record<string, string | string[]> = {}
  for (const line of header.split('\n')) {
    const trimmed = line.trim()
    if (!trimmed || trimmed.startsWith('#')) continue
    const colon = trimmed.indexOf(':')
    if (colon === -1) continue
    const key = trimmed.slice(0, colon).trim()
    const value = trimmed.slice(colon + 1).trim()
    fields[key] = value.startsWith('[') ? parseList(value) : parseScalar(value)
  }
  return { fields, body }
}

export function parseHelpDocument(raw: string, sourceName = 'article'): ParsedHelpDocument {
  const { fields, body } = splitFrontmatter(raw)
  const asString = (key: string): string => {
    const value = fields[key]
    return typeof value === 'string' ? value : ''
  }
  const asList = (key: string): string[] => {
    const value = fields[key]
    if (Array.isArray(value)) return value
    return typeof value === 'string' && value ? [value] : []
  }
  const slug = asString('slug')
  const title = asString('title')
  if (!slug || !title) {
    throw new Error(`Help article ${sourceName} needs a slug and a title.`)
  }
  const order = Number.parseInt(asString('order') || '100', 10)
  return {
    meta: {
      slug,
      title,
      category: asString('category') || 'Guides',
      order: Number.isFinite(order) ? order : 100,
      summary: asString('summary'),
      contexts: asList('contexts'),
      related: asList('related'),
    },
    body,
  }
}

/** Strips markdown syntax so search matches on the words the reader actually sees. */
export function plainText(markdown: string): string {
  return markdown
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/!\[[^\]]*\]\([^)]*\)/g, ' ')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/[#>*_`|~-]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

export function searchHelp(entries: readonly HelpSearchEntry[], query: string): HelpSearchHit[] {
  const terms = query.toLowerCase().split(/\s+/).filter(Boolean)
  if (!terms.length) return []
  const hits: HelpSearchHit[] = []
  for (const entry of entries) {
    const title = entry.title.toLowerCase()
    const summary = entry.summary.toLowerCase()
    const text = entry.text.toLowerCase()
    let score = 0
    let matchedAll = true
    for (const term of terms) {
      let termScore = 0
      if (title.includes(term)) termScore += 10
      if (entry.slug.toLowerCase().includes(term)) termScore += 6
      if (summary.includes(term)) termScore += 4
      if (entry.category.toLowerCase().includes(term)) termScore += 3
      const occurrences = text.split(term).length - 1
      if (occurrences > 0) termScore += Math.min(occurrences, 5)
      if (termScore === 0) {
        matchedAll = false
        break
      }
      score += termScore
    }
    if (matchedAll && score > 0) hits.push({ slug: entry.slug, score })
  }
  return hits.sort((a, b) => b.score - a.score)
}
