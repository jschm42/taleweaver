/**
 * Pure helpers for library sources: the source picker (composables/useLibrarySources.ts) and
 * the admin settings (composables/useSourceSettings.ts).
 */
import type { BuiltinSource, SourceSettings } from '@/services/librarySettingsService'

/**
 * The first candidate that names an available source, else the first source, else `''`
 * (the server then answers with its default source).
 */
export function pickSourceId(candidates: Array<string | null | undefined>, available: string[]): string {
  const known = new Set(available)
  return candidates.find((id): id is string => Boolean(id) && known.has(id as string)) ?? available[0] ?? ''
}

/** Sources that can be the default: the built-in one (when on) and every named server source. */
export function defaultSourceOptions(
  settings: SourceSettings,
  builtin: BuiltinSource,
): { value: string; label: string }[] {
  const options = settings.builtin_enabled ? [{ value: builtin.id, label: builtin.name }] : []
  for (const source of settings.sources) {
    if (source.id && source.name.trim()) {
      options.push({ value: `server:${source.id}`, label: source.name })
    }
  }
  return options
}

export function defaultSourceError(settings: SourceSettings, builtin: BuiltinSource): string | null {
  const options = defaultSourceOptions(settings, builtin)
  const valid = options.length === 0 || options.some(({ value }) => value === settings.default_source_id)
  return valid ? null : 'Pick one of the available sources.'
}
