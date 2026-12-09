/**
 * Pure helpers for the adventure library source picker (see composables/useLibrarySources.ts).
 */

/**
 * The first candidate that names an available source, else the first source, else `''`
 * (the server then answers with its default source).
 */
export function pickSourceId(candidates: Array<string | null | undefined>, available: string[]): string {
  const known = new Set(available)
  return candidates.find((id): id is string => Boolean(id) && known.has(id as string)) ?? available[0] ?? ''
}

/** `user:abc` -> `abc`; the API takes own source ids without the kind prefix. */
export function ownSourceLocalId(id: string): string {
  return id.startsWith('user:') ? id.slice('user:'.length) : id
}
