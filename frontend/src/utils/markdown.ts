/**
 * Small, dependency-free Markdown renderer for player-facing help articles and the TaleClash
 * rules. It returns semantic HTML with stable `tw-md-*` classes (styled by assets/help.css) and
 * the list of headings for a table of contents. Sanitize the HTML with DOMPurify in the
 * component that renders it.
 */

export interface MarkdownHeading {
  id: string
  text: string
  level: number
}

export interface MarkdownResult {
  html: string
  headings: MarkdownHeading[]
}

export function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

export function stripFrontmatter(markdown: string): string {
  const normalized = markdown.replace(/\r\n/g, '\n')
  if (!normalized.startsWith('---\n')) return normalized
  const end = normalized.indexOf('\n---\n', 4)
  if (end === -1) return normalized
  return normalized.slice(end + 5)
}

export function slugifyHeading(text: string): string {
  const slug = text
    .toLowerCase()
    .replace(/`/g, '')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
  return slug || 'section'
}

function safeUrl(url: string): string | null {
  const trimmed = url.trim()
  if (!trimmed) return null
  if (/^(https?:|mailto:)/i.test(trimmed)) return trimmed
  // Same-origin relative URLs, anchors and the in-app help link scheme.
  if (/^(\/|\.\/|\.\.\/|#|help:)/i.test(trimmed)) return trimmed
  return null
}

/** Renders inline markdown (code, images, links, bold, italic) for an already plain line. */
export function renderInline(text: string): string {
  const codeSpans: string[] = []
  const escaped = escapeHtml(text).replace(/\\\|/g, '|').replace(/`([^`]+)`/g, (_match, code: string) => {
    codeSpans.push(`<code>${code}</code>`)
    return `\uE000${codeSpans.length - 1}\uE001`
  })

  let rendered = escaped.replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, (match, alt: string, url: string) => {
    const href = safeUrl(url)
    if (!href) return match
    return `<img class="tw-md-image" src="${href}" alt="${alt}" loading="lazy" />`
  })

  rendered = rendered.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (match, label: string, url: string) => {
    const href = safeUrl(url)
    if (!href) return match
    if (href.toLowerCase().startsWith('help:')) {
      const topic = href.slice(5).replace(/^\/+/, '')
      return `<a class="tw-md-link" href="#help-${escapeHtml(topic)}" data-help-topic="${escapeHtml(topic)}">${label}</a>`
    }
    if (/^help\//i.test(href)) {
      const topic = href.slice(5).replace(/\.md$/i, '')
      return `<a class="tw-md-link" href="#help-${escapeHtml(topic)}" data-help-topic="${escapeHtml(topic)}">${label}</a>`
    }
    const external = /^https?:/i.test(href)
    return `<a class="tw-md-link" href="${href}"${external ? ' target="_blank" rel="noopener noreferrer"' : ''}>${label}</a>`
  })

  rendered = rendered
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|\W)__([^_]+)__(?!\w)/g, '$1<strong>$2</strong>')
    .replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>')
    // Ids such as OLD_BRASS_KEY keep their underscores.
    .replace(/(^|\W)_([^_\n]+)_(?!\w)/g, '$1<em>$2</em>')

  return rendered.replace(/\uE000(\d+)\uE001/g, (_match, index: string) => codeSpans[Number(index)] ?? '')
}

function splitTableRow(line: string): string[] {
  const inner = line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
  const cells: string[] = []
  let current = ''
  for (let index = 0; index < inner.length; index += 1) {
    const char = inner[index]
    if (char === '\\' && inner[index + 1] === '|') {
      current += '|'
      index += 1
      continue
    }
    if (char === '|') {
      cells.push(current.trim())
      current = ''
      continue
    }
    current += char
  }
  cells.push(current.trim())
  return cells
}

const TABLE_DIVIDER = /^\|?[\s:|-]+\|?$/
const HEADING_LINE = /^(#{1,6})\s+(.*?)\s*#*$/
const UNORDERED_LINE = /^[-*+]\s+(.*)$/
const ORDERED_LINE = /^\d+\.\s+(.*)$/
const IMAGE_LINE = /^!\[([^\]]*)\]\(([^)\s]+)\)$/
const FENCE_LINE = /^```([\w+-]*)\s*$/
const HR_LINE = /^(---|\*\*\*|___)$/

function isBlockStart(line: string): boolean {
  return (
    HEADING_LINE.test(line)
    || UNORDERED_LINE.test(line)
    || ORDERED_LINE.test(line)
    || FENCE_LINE.test(line)
    || HR_LINE.test(line)
    || IMAGE_LINE.test(line)
    || line.startsWith('>')
    || (line.startsWith('|') && line.endsWith('|'))
  )
}

export function renderMarkdown(markdown: string): MarkdownResult {
  const source = stripFrontmatter(markdown).replace(/\r\n/g, '\n')
  const lines = source.split('\n')
  const out: string[] = []
  const headings: MarkdownHeading[] = []
  const usedIds = new Map<string, number>()
  let paragraph: string[] = []
  let listTag: 'ul' | 'ol' | null = null
  let quoteLines: string[] = []
  let tableRows: string[][] | null = null

  const closeParagraph = (): void => {
    if (!paragraph.length) return
    out.push(`<p>${renderInline(paragraph.join(' '))}</p>`)
    paragraph = []
  }

  const closeList = (): void => {
    if (!listTag) return
    out.push(`</${listTag}>`)
    listTag = null
  }

  const closeQuote = (): void => {
    if (!quoteLines.length) return
    const inner = quoteLines.map((line) => renderInline(line)).join('<br />')
    out.push(`<blockquote class="tw-md-note">${inner}</blockquote>`)
    quoteLines = []
  }

  const closeTable = (): void => {
    if (!tableRows) return
    const [header, ...body] = tableRows
    const headHtml = header.map((cell) => `<th>${renderInline(cell)}</th>`).join('')
    const bodyHtml = body
      .map((row) => `<tr>${row.map((cell) => `<td>${renderInline(cell)}</td>`).join('')}</tr>`)
      .join('')
    out.push(`<div class="tw-md-table"><table><thead><tr>${headHtml}</tr></thead><tbody>${bodyHtml}</tbody></table></div>`)
    tableRows = null
  }

  const closeBlocks = (): void => {
    closeParagraph()
    closeList()
    closeQuote()
    closeTable()
  }

  const pushHeading = (level: number, text: string): void => {
    const base = slugifyHeading(text)
    const count = (usedIds.get(base) ?? 0) + 1
    usedIds.set(base, count)
    const id = count === 1 ? base : `${base}-${count}`
    const clamped = Math.min(level, 4)
    headings.push({ id, text: text.replace(/`/g, ''), level: clamped })
    out.push(`<h${clamped} id="${id}" class="tw-md-heading tw-md-h${clamped}">${renderInline(text)}</h${clamped}>`)
  }

  let index = 0
  while (index < lines.length) {
    const raw = lines[index]
    const line = raw.trim()

    if (!line) {
      closeBlocks()
      index += 1
      continue
    }

    const fence = line.match(FENCE_LINE)
    if (fence) {
      closeBlocks()
      index += 1
      const codeLines: string[] = []
      while (index < lines.length && !FENCE_LINE.test(lines[index].trim())) {
        codeLines.push(lines[index])
        index += 1
      }
      index += 1
      const language = fence[1] ? ` class="language-${escapeHtml(fence[1])}"` : ''
      out.push(`<pre class="tw-md-pre"><code${language}>${escapeHtml(codeLines.join('\n'))}</code></pre>`)
      continue
    }

    const heading = line.match(HEADING_LINE)
    if (heading) {
      closeBlocks()
      pushHeading(heading[1].length, heading[2])
      index += 1
      continue
    }

    if (HR_LINE.test(line)) {
      closeBlocks()
      out.push('<hr class="tw-md-hr" />')
      index += 1
      continue
    }

    if (line.startsWith('>')) {
      closeParagraph()
      closeList()
      closeTable()
      quoteLines.push(line.replace(/^>\s?/, ''))
      index += 1
      continue
    }

    if (line.startsWith('|') && line.endsWith('|')) {
      closeParagraph()
      closeList()
      closeQuote()
      const rows: string[][] = tableRows ?? []
      if (!TABLE_DIVIDER.test(line)) rows.push(splitTableRow(line))
      tableRows = rows
      index += 1
      continue
    }

    const image = line.match(IMAGE_LINE)
    if (image) {
      closeBlocks()
      const src = safeUrl(image[2])
      if (src) {
        const caption = image[1] ? `<figcaption>${renderInline(image[1])}</figcaption>` : ''
        out.push(`<figure class="tw-md-figure"><img class="tw-md-image" src="${src}" alt="${escapeHtml(image[1])}" loading="lazy" />${caption}</figure>`)
      }
      index += 1
      continue
    }

    const unordered = line.match(UNORDERED_LINE)
    if (unordered) {
      closeParagraph()
      closeQuote()
      closeTable()
      if (listTag !== 'ul') {
        closeList()
        out.push('<ul>')
        listTag = 'ul'
      }
      out.push(`<li>${renderInline(unordered[1])}</li>`)
      index += 1
      continue
    }

    const ordered = line.match(ORDERED_LINE)
    if (ordered) {
      closeParagraph()
      closeQuote()
      closeTable()
      if (listTag !== 'ol') {
        closeList()
        out.push('<ol>')
        listTag = 'ol'
      }
      out.push(`<li>${renderInline(ordered[1])}</li>`)
      index += 1
      continue
    }

    // Paragraph text: plain continuation lines join the open paragraph; anything else flushes.
    closeList()
    closeQuote()
    closeTable()
    if (isBlockStart(line)) {
      closeParagraph()
    }
    paragraph.push(line)
    index += 1
  }

  closeBlocks()
  return { html: out.join('\n'), headings }
}
