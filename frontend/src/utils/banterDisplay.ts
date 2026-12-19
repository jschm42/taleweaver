const EMOTION_TAG_RE = /\[([A-Za-z][A-Za-z ,'-]{0,38})\]/g

export interface ParsedBanter {
  tags: string[]
  text: string
}

/** Splits canonical TTS emotion tags (e.g. `[amused]`) from visible banter dialogue. */
export function parseBanterDisplay(raw: string): ParsedBanter {
  const input = String(raw || '').trim()
  if (!input) return { tags: [], text: '' }

  const tags: string[] = []
  const cleaned = input.replace(EMOTION_TAG_RE, (_match, inner: string) => {
    const normalized = inner.trim().toLowerCase()
    if (normalized && !tags.includes(normalized)) {
      tags.push(normalized)
    }
    return ' '
  })

  const text = cleaned.replace(/\s+/g, ' ').trim()
  return { tags, text: text || input }
}
