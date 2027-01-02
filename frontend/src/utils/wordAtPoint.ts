/**
 * Extracts the tapped word and its surrounding sentence from a pointer click without
 * altering the bubble's DOM markup or skins. Uses `Intl.Segmenter` so languages without
 * spaces (Japanese, Chinese, Thai) are segmented accurately.
 */

const LANGUAGE_TO_BCP47: Record<string, string> = {
  German: 'de',
  English: 'en',
  French: 'fr',
  Spanish: 'es',
  Italian: 'it',
  Japanese: 'ja',
  Chinese: 'zh',
  Russian: 'ru',
  Portuguese: 'pt',
}

export function resolveLocaleHint(languageName?: string | null): string | undefined {
  const key = String(languageName || '').trim()
  return key ? LANGUAGE_TO_BCP47[key] || undefined : undefined
}

type IntlSegment = { segment: string; index: number; isWordLike?: boolean }
type IntlSegmenterCtor = new (
  locale?: string,
  options?: { granularity: 'word' | 'sentence' },
) => { segment: (input: string) => Iterable<IntlSegment> }

function getSegmenter(): IntlSegmenterCtor | undefined {
  if (typeof Intl === 'undefined') return undefined
  return (Intl as unknown as { Segmenter?: IntlSegmenterCtor }).Segmenter
}

export function extractWordAtOffset(text: string, offset: number, localeHint?: string): string {
  if (!text) return ''
  const clamped = Math.max(0, Math.min(offset, text.length))

  const Segmenter = getSegmenter()
  if (Segmenter) {
    const segmenter = new Segmenter(localeHint, { granularity: 'word' })
    for (const seg of segmenter.segment(text)) {
      if (!seg.isWordLike) continue
      const end = seg.index + seg.segment.length
      if (clamped >= seg.index && (clamped < end || (clamped === text.length && clamped === end))) {
        return seg.segment
      }
    }
    return ''
  }

  // Fallback for environments without Intl.Segmenter
  const left = text.slice(0, clamped).match(/[\p{L}\p{N}_'-]+$/u)?.[0] || ''
  const right = text.slice(clamped).match(/^[\p{L}\p{N}_'-]+/u)?.[0] || ''
  return `${left}${right}`.trim()
}

export function extractSentenceAtOffset(text: string, offset: number, localeHint?: string): string {
  const cleaned = text.replace(/\s+/g, ' ').trim()
  if (!cleaned) return ''
  if (cleaned.length <= 500) return cleaned

  const clamped = Math.max(0, Math.min(offset, text.length))
  const Segmenter = getSegmenter()
  if (Segmenter) {
    const segmenter = new Segmenter(localeHint, { granularity: 'sentence' })
    for (const seg of segmenter.segment(text)) {
      const end = seg.index + seg.segment.length
      if (clamped >= seg.index && (clamped < end || (clamped === text.length && clamped === end))) {
        const sentence = seg.segment.replace(/\s+/g, ' ').trim()
        if (sentence) return sentence.slice(0, 1800)
      }
    }
  }

  const start = Math.max(0, clamped - 250)
  const end = Math.min(text.length, clamped + 250)
  return text.slice(start, end).replace(/\s+/g, ' ').trim()
}

export interface WordTapResult {
  word: string
  sentence: string
  rect: DOMRect
}

function caretNodeAtPoint(x: number, y: number): { node: Node; offset: number } | null {
  const doc = document as Document & {
    caretPositionFromPoint?: (x: number, y: number) => { offsetNode: Node; offset: number } | null
    caretRangeFromPoint?: (x: number, y: number) => Range | null
  }
  if (typeof doc.caretPositionFromPoint === 'function') {
    const pos = doc.caretPositionFromPoint(x, y)
    if (pos?.offsetNode) return { node: pos.offsetNode, offset: pos.offset }
  }
  if (typeof doc.caretRangeFromPoint === 'function') {
    const range = doc.caretRangeFromPoint(x, y)
    if (range?.startContainer) return { node: range.startContainer, offset: range.startOffset }
  }
  return null
}

function isPointNearOffset(node: Node, offset: number, x: number, y: number): boolean {
  const len = node.textContent?.length ?? 0
  if (len === 0) return false
  const range = document.createRange()
  const start = Math.max(0, Math.min(offset, len - 1))
  const end = Math.min(len, start + 1)
  range.setStart(node, start)
  range.setEnd(node, end)
  const rect = range.getBoundingClientRect()
  const margin = 14
  return (
    x >= rect.left - margin &&
    x <= rect.right + margin &&
    y >= rect.top - margin &&
    y <= rect.bottom + margin
  )
}

function globalOffsetInContainer(container: HTMLElement, targetNode: Node, localOffset: number): number {
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT)
  let total = 0
  let current = walker.nextNode()
  while (current) {
    if (current === targetNode) return total + localOffset
    total += current.textContent?.length ?? 0
    current = walker.nextNode()
  }
  return localOffset
}

export function extractWordAndSentenceFromEvent(
  event: MouseEvent,
  container: HTMLElement,
  localeHint?: string,
): WordTapResult | null {
  const selection = window.getSelection()
  if (selection && !selection.isCollapsed && selection.toString().trim().length > 0) {
    return null
  }

  const targetEl = event.target as HTMLElement | null
  if (targetEl?.closest('button, a, input, textarea, select, .tw-speaker, .tw-choice-number, .tw-reading-translation')) {
    return null
  }

  const caret = caretNodeAtPoint(event.clientX, event.clientY)
  if (!caret || caret.node.nodeType !== Node.TEXT_NODE) return null
  if (!container.contains(caret.node)) return null
  if (!isPointNearOffset(caret.node, caret.offset, event.clientX, event.clientY)) return null

  const nodeText = caret.node.textContent || ''
  const word = extractWordAtOffset(nodeText, caret.offset, localeHint)
  if (!word) return null

  const blockEl = (caret.node.parentElement?.closest('p, div, section, li') as HTMLElement | null) || container
  const scopeEl = container.contains(blockEl) ? blockEl : container
  const fullText = scopeEl.textContent || nodeText
  const globalOffset = globalOffsetInContainer(scopeEl, caret.node, caret.offset)
  const sentence = extractSentenceAtOffset(fullText, globalOffset, localeHint) || nodeText.trim()

  const range = document.createRange()
  const start = Math.max(0, Math.min(caret.offset, nodeText.length - 1))
  range.setStart(caret.node, start)
  range.setEnd(caret.node, Math.min(nodeText.length, start + 1))

  return {
    word,
    sentence,
    rect: range.getBoundingClientRect(),
  }
}
