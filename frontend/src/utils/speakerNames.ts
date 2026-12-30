/**
 * Matching of a dialogue speaker label to a character name.
 *
 * The narrator often shortens or reorders names: "Pip Fenwick" or "Fenwick" for
 * "Professor Pip Fenwick", "Grimsby" for "Grimsby the Gargoyle". A label counts as a short
 * name when its words appear as a contiguous run of whole words in the full name.
 */

function nameWords(name: string): string[] {
  return name
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s'’-]/gu, ' ')
    .split(/\s+/)
    .filter(Boolean)
}

/** True when the shorter name's words appear as a contiguous whole-word run in the longer one. */
export function isShortNameOf(speaker: string, name: string): boolean {
  const a = nameWords(speaker)
  const b = nameWords(name)
  if (!a.length || !b.length || a.length === b.length) return false
  const [shortWords, longWords] = a.length < b.length ? [a, b] : [b, a]
  for (let start = 0; start + shortWords.length <= longWords.length; start++) {
    if (shortWords.every((word, i) => longWords[start + i] === word)) return true
  }
  return false
}

const TITLES = new Map(Object.entries({
  dr: 'doctor', doctor: 'doctor', prof: 'professor', professor: 'professor',
  mr: 'mr', mister: 'mr', mrs: 'mrs', ms: 'ms', miss: 'ms', sir: 'sir', lady: 'lady', lord: 'lord',
  capt: 'captain', captain: 'captain', sgt: 'sergeant', sergeant: 'sergeant', lt: 'lieutenant', lieutenant: 'lieutenant',
  chief: 'chief', commander: 'commander', officer: 'officer', detective: 'detective', inspector: 'inspector',
  father: 'father', mother: 'mother', brother: 'brother', sister: 'sister',
}))

/** Removes stage directions: "Marsh (over the radio)" and "Marsh's voice" are both "Marsh". */
function withoutStageDirections(speaker: string): string {
  return speaker.replace(/\([^)]*\)?/g, ' ').replace(/['’]s\s+voice\s*$/i, '').trim()
}

function splitTitles(name: string): { titles: string[]; words: string[] } {
  const all = nameWords(name)
  return {
    titles: all.flatMap((word) => TITLES.get(word) ?? []),
    words: all.filter((word) => !TITLES.has(word)),
  }
}

/** "Dr. Marsh" for "Dr. Helena Marsh": the words match in order, gaps allowed, titles agree. */
function isLooseNameOf(speaker: string, name: string): boolean {
  const a = splitTitles(speaker)
  const b = splitTitles(name)
  if (!a.words.length || !b.words.length) return false
  if (a.titles.length && b.titles.length && !a.titles.some((title) => b.titles.includes(title))) return false
  const [shortWords, longWords] = a.words.length <= b.words.length ? [a.words, b.words] : [b.words, a.words]
  let matched = 0
  for (const word of longWords) if (word === shortWords[matched]) matched++
  return matched === shortWords.length
}

/**
 * The single candidate whose name the speaker label shortens, or undefined when none or
 * several match (two "Captain ..." characters must never swap portraits or voices). Looser forms
 * (left out first names, stage directions) only count when no plain short name matches.
 */
export function uniqueShortNameMatch<T>(speaker: string, candidates: T[], nameOf: (candidate: T) => string): T | undefined {
  const matches = candidates.filter((candidate) => isShortNameOf(speaker, nameOf(candidate)))
  if (matches.length) return matches.length === 1 ? matches[0] : undefined
  const label = withoutStageDirections(speaker)
  const same = candidates.filter((candidate) => nameWords(label).join(' ') === nameWords(nameOf(candidate)).join(' '))
  if (same.length === 1) return same[0]
  const loose = candidates.filter((candidate) => isLooseNameOf(label, nameOf(candidate)))
  return loose.length === 1 ? loose[0] : undefined
}
