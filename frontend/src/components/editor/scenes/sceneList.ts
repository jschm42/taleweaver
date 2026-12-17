/** Search, property filter and dynamic scene entries of the editor's Scenes page. */

/** What the list shows about a scene besides its own columns. */
export interface SceneFacts {
  /** Exits that lead out of the scene, two-way exits from both ends. */
  exits: number
  characters: number
  items: number
  hasImage: boolean
  hasScript: boolean
}

type DynamicZone = Record<string, unknown>

export interface ListedScene {
  id: string
  label?: string | null
  name?: string | null
  audio_track_id?: string | null
  dynamic_zone?: DynamicZone | null
  is_respawn_point?: boolean | null
  is_fast_travel_point?: boolean | null
}

interface ListedExit {
  id?: string | null
  from_scene_id?: string | null
  to_scene_id?: string | null
  exit_type?: string | null
  label?: string | null
  dynamic_zone?: DynamicZone | null
}

interface Placed {
  current_scene_id?: string | null
}

/** A zone works only with a theme and when not switched off (`normalize_dynamic_zone` in the engine). */
export function isActiveZone(zone: DynamicZone | null | undefined): zone is DynamicZone {
  return Boolean(zone && zone.enabled !== false && String(zone.theme || '').trim())
}

const PROPERTIES: { value: string; label: string; holds: (scene: ListedScene, facts: SceneFacts) => boolean }[] = [
  { value: 'no-image', label: 'Without image', holds: (_scene, facts) => !facts.hasImage },
  { value: 'no-exit', label: 'Without exits', holds: (_scene, facts) => !facts.exits },
  { value: 'empty', label: 'Without characters and items', holds: (_scene, facts) => !facts.characters && !facts.items },
  { value: 'scripts', label: 'With scripts', holds: (_scene, facts) => facts.hasScript },
  { value: 'music', label: 'With own music', holds: (scene) => Boolean(scene.audio_track_id) },
  { value: 'respawn', label: 'Revival points', holds: (scene) => Boolean(scene.is_respawn_point) },
  { value: 'fast-travel', label: 'Fast travel points', holds: (scene) => Boolean(scene.is_fast_travel_point) },
  { value: 'dynamic', label: 'Dynamic zones', holds: (scene) => isActiveZone(scene.dynamic_zone) },
]

/** Scene ids are compared ignoring case, like in the region and scene filter. */
export function sceneKey(id: unknown): string {
  return String(id ?? '').trim().toUpperCase()
}

export function sceneTitle(scene: ListedScene): string {
  return String(scene.label || scene.name || scene.id)
}

/** Every word of the search must occur in the text. */
export function matchesWords(text: string, search: string): boolean {
  const haystack = text.toLowerCase()
  return search.toLowerCase().split(/\s+/).every((word) => haystack.includes(word))
}

export function matchesScene(scene: ListedScene, facts: SceneFacts, search: string, property: string): boolean {
  const wanted = PROPERTIES.find((entry) => entry.value === property)
  if (wanted && !wanted.holds(scene, facts)) return false
  return matchesWords(`${scene.id} ${sceneTitle(scene)}`, search)
}

/** The properties at least one scene has, with their counts. */
export function propertyOptions(scenes: ListedScene[], factsOf: (scene: ListedScene) => SceneFacts): { value: string; label: string }[] {
  const options = PROPERTIES.map(({ value, label, holds }) => ({
    value,
    label,
    count: scenes.filter((scene) => holds(scene, factsOf(scene))).length,
  }))
  return [
    { value: '', label: 'All scenes' },
    ...options.filter((option) => option.count).map(({ value, label, count }) => ({ value, label: `${label} (${count})` })),
  ]
}

/** Number of entries per scene key. */
export function countByScene(entries: Placed[]): Map<string, number> {
  const counts = new Map<string, number>()
  for (const entry of entries) {
    const key = sceneKey(entry.current_scene_id)
    counts.set(key, (counts.get(key) ?? 0) + 1)
  }
  return counts
}

/** Number of exits that lead out of each scene. */
export function countExits(exits: ListedExit[]): Map<string, number> {
  const starts = exits.flatMap((exit) => {
    const twoWay = String(exit.exit_type || '').toLowerCase() === 'bidirectional'
    return twoWay ? [exit.from_scene_id, exit.to_scene_id] : [exit.from_scene_id]
  })
  return countByScene(starts.map((id) => ({ current_scene_id: id })))
}

/** A room that is only generated in play, behind a dynamic exit. */
export interface DynamicScene {
  key: string
  fromSceneId: string
  fromSceneLabel: string
  exitLabel: string
  theme: string
  maxDepth: number
  dangerLevel: string
  maxNpcs: number | null
  audioMode: string | null
}

/** One entry per target of the dynamic exits. */
export function dynamicScenes(exits: ListedExit[], sceneLabel: (sceneId: string) => string): DynamicScene[] {
  const found = new Map<string, DynamicScene>()
  for (const exit of exits) {
    const zone = exit.dynamic_zone
    if (!isActiveZone(zone)) continue
    const fromSceneId = String(exit.from_scene_id || '').trim()
    const key = String(exit.to_scene_id || '').trim() || String(exit.id || `${fromSceneId}_${exit.label}`)
    if (found.has(key)) continue
    found.set(key, {
      key,
      fromSceneId,
      fromSceneLabel: sceneLabel(fromSceneId),
      exitLabel: String(exit.label || 'Dynamic exit'),
      theme: String(zone.theme).trim(),
      maxDepth: Number(zone.max_depth ?? 3),
      dangerLevel: String(zone.danger_level || 'medium'),
      maxNpcs: zone.max_npcs === null || zone.max_npcs === undefined ? null : Number(zone.max_npcs),
      audioMode: zone.audio_mode ? String(zone.audio_mode) : null,
    })
  }
  return [...found.values()]
}
