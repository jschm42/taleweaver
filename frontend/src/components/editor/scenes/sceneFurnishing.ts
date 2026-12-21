/** Limits of a scene's decorations (backend: engine/world/scene_furnishing.py). */
export const MAX_DECORATIONS = 7
export const MAX_DECORATION_LENGTH = 100

/** Existing decorations plus the new ones: no blanks, no repeats, never more than the limit. */
export function mergeDecorations(current: string[], added: string[]): string[] {
  const seen = new Set(current.map((entry) => entry.toLowerCase()))
  const fresh: string[] = []
  for (const raw of added) {
    const text = raw.trim().slice(0, MAX_DECORATION_LENGTH)
    if (!text || seen.has(text.toLowerCase())) continue
    seen.add(text.toLowerCase())
    fresh.push(text)
  }
  return [...current, ...fresh].slice(0, MAX_DECORATIONS)
}

/** The scenes "Furnish region" works on: those without any decoration yet. */
export function bareScenes<T extends { decorations: string[] }>(scenes: T[]): T[] {
  return scenes.filter((scene) => scene.decorations.length === 0)
}
