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
