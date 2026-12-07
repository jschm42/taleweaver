/**
 * Filtering and display helpers of the "My characters" overview. No imports, so the logic can be
 * tested on its own (tests/characterFilter.test.mjs).
 */

export interface FilterableCharacter {
  sheet: { name?: string; tags?: string[]; teaser?: string; description?: string }
}

export interface CharacterFilter {
  /** Part of the name, case-insensitive. */
  name: string
  /** Tags a character must all carry. */
  tags: string[]
}

export const BIO_LIMIT = 320

/** The characters whose name contains the text and that carry every chosen tag. */
export function filterCharacters<T extends FilterableCharacter>(characters: T[], filter: CharacterFilter): T[] {
  const needle = filter.name.trim().toLowerCase()
  const wanted = filter.tags.map((tag) => tag.toLowerCase())
  return characters.filter((character) => {
    const name = (character.sheet.name ?? '').toLowerCase()
    const tags = (character.sheet.tags ?? []).map((tag) => tag.toLowerCase())
    return (!needle || name.includes(needle)) && wanted.every((tag) => tags.includes(tag))
  })
}

/** Every tag used in the library, sorted, without duplicates. */
export function libraryTags(characters: FilterableCharacter[]): string[] {
  const tags = new Set(characters.flatMap((character) => character.sheet.tags ?? []))
  return [...tags].sort((a, b) => a.localeCompare(b))
}

/** The hover bio: the backstory (else the teaser), cut at a word near `limit` characters. */
export function shortBio(character: FilterableCharacter, limit = BIO_LIMIT): string {
  const text = (character.sheet.description || character.sheet.teaser || '').replace(/\s+/g, ' ').trim()
  if (text.length <= limit) return text
  const cut = text.slice(0, limit)
  const space = cut.lastIndexOf(' ')
  return `${(space > limit * 0.6 ? cut.slice(0, space) : cut).replace(/[\s,.;:!?-]+$/, '')}…`
}
