/**
 * Lightweight Markdown-to-HTML formatter for TaleWeaver "What's New" entries.
 * Escapes raw HTML first so callers get safe markup even before DOMPurify sanitization.
 * Supports headings, paragraphs, bullet lists, horizontal rules, bold, italic, inline code,
 * internal feature links (`/cards`, `/decks`, ...) and safe http(s) links.
 */

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function renderLink(label: string, rawUrl: string): string {
  const url = rawUrl.trim()
  if (url.startsWith('/') && !url.startsWith('//')) {
    return `<a href="${escapeHtml(url)}" data-tw-internal-link="true" class="text-aether-primary hover:underline font-semibold">${label}</a>`
  }
  if (/^https?:\/\//i.test(url)) {
    return `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer" class="text-aether-primary hover:underline font-semibold">${label}</a>`
  }
  return label
}

function renderInline(raw: string): string {
  const escaped = escapeHtml(raw)
  return escaped
    .replace(/`([^`]+)`/g, '<code class="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[12px] text-amber-200">$1</code>')
    .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_m, label: string, url: string) => renderLink(label, url))
    .replace(/\*\*([^*]+)\*\*/g, '<strong class="font-bold text-white">$1</strong>')
    .replace(/\*([^*]+)\*/g, '<em class="italic text-slate-200">$1</em>')
}

export function renderWhatsNewMarkdown(markdown: string): string {
  const lines = (markdown || '').replace(/\r\n?/g, '\n').split('\n')
  const html: string[] = []
  let inList = false
  let paragraphLines: string[] = []

  const flushParagraph = (): void => {
    if (paragraphLines.length === 0) return
    html.push(`<p class="text-sm leading-relaxed text-slate-300">${paragraphLines.map(renderInline).join('<br>')}</p>`)
    paragraphLines = []
  }

  const closeList = (): void => {
    if (!inList) return
    html.push('</ul>')
    inList = false
  }

  for (const rawLine of lines) {
    const trimmed = rawLine.trim()
    if (!trimmed) {
      flushParagraph()
      closeList()
      continue
    }

    if (/^---+$/.test(trimmed)) {
      flushParagraph()
      closeList()
      html.push('<hr class="border-white/10 my-3" />')
      continue
    }

    const heading = trimmed.match(/^(#{1,3})\s+(.*)$/)
    if (heading) {
      flushParagraph()
      closeList()
      const level = heading[1].length
      const cls =
        level === 1
          ? 'text-lg font-bold text-white'
          : level === 2
            ? 'text-base font-bold text-white'
            : 'text-sm font-bold text-aether-primary uppercase tracking-wider'
      html.push(`<h${level} class="${cls}">${renderInline(heading[2])}</h${level}>`)
      continue
    }

    const bullet = trimmed.match(/^[-*]\s+(.*)$/)
    if (bullet) {
      flushParagraph()
      if (!inList) {
        html.push('<ul class="list-disc pl-5 space-y-1.5 text-sm text-slate-300">')
        inList = true
      }
      html.push(`<li>${renderInline(bullet[1])}</li>`)
      continue
    }

    closeList()
    paragraphLines.push(trimmed)
  }

  flushParagraph()
  closeList()
  return html.join('\n')
}
