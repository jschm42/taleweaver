/**
 * The adventure's ids offered by "Insert ID" in the script editor. AdventureEditorView provides
 * them; script editors outside an adventure (e.g. "My characters") get none and hide the button.
 */
import type { ComputedRef, InjectionKey } from 'vue'

export type ScriptEntityType = 'OBJECT' | 'NPC' | 'SCENE' | 'EXIT' | 'QUEST' | 'CHAPTER'

export interface ScriptEntity {
  id: string
  name: string
  type: ScriptEntityType
  /** Shown next to the name, e.g. the item's scene or where an exit leads. */
  detail?: string
}

export const SCRIPT_ENTITY_LABELS: Record<ScriptEntityType, string> = {
  OBJECT: 'Items',
  NPC: 'Characters',
  SCENE: 'Scenes',
  EXIT: 'Exits',
  QUEST: 'Quests',
  CHAPTER: 'Chapters',
}

export const SCRIPT_ENTITIES: InjectionKey<ComputedRef<ScriptEntity[]>> = Symbol('script-entities')

interface EntitySources {
  /** Scenes, characters and items as the editor's reference fields list them. */
  references: { id: string; name: string; type?: string; sceneLabel?: string }[]
  exits?: unknown
  quests?: unknown
  chapters?: unknown
}

type RawEntry = Record<string, unknown>

function entries(raw: unknown): RawEntry[] {
  return Array.isArray(raw) ? raw.filter((entry) => entry && typeof entry === 'object' && entry.id) : []
}

function named(entry: RawEntry, type: ScriptEntityType): ScriptEntity {
  const id = String(entry.id)
  return { id, name: String(entry.title || entry.label || entry.name || id), type }
}

export function collectScriptEntities({ references, exits, quests, chapters }: EntitySources): ScriptEntity[] {
  const sceneNames = new Map(references.filter((r) => r.type === 'SCENE').map((r) => [r.id, r.name]))
  const sceneName = (id: unknown): string => sceneNames.get(String(id)) ?? String(id ?? '')
  return [
    ...references.map((r) => ({ id: r.id, name: r.name, type: r.type as ScriptEntityType, detail: r.sceneLabel })),
    ...entries(exits).map((exit) => ({
      ...named(exit, 'EXIT'),
      detail: `${sceneName(exit.from_scene_id)} → ${sceneName(exit.to_scene_id)}`,
    })),
    ...entries(quests).map((quest) => named(quest, 'QUEST')),
    ...entries(chapters).map((chapter) => named(chapter, 'CHAPTER')),
  ]
}

/** Entities of one type (or all) whose id, name or detail contain every word of the query. */
export function filterScriptEntities(entities: ScriptEntity[], query: string, type: ScriptEntityType | 'ALL'): ScriptEntity[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  return entities.filter((entity) => {
    if (type !== 'ALL' && entity.type !== type) return false
    const text = `${entity.id} ${entity.name} ${entity.detail ?? ''}`.toLowerCase()
    return words.every((word) => text.includes(word))
  })
}

/** The id as a Python string; without quotes when the cursor already stands inside or at one. */
export function idLiteral(id: string, before: string, after: string): string {
  const isQuote = (char: string): boolean => char === '"' || char === "'"
  return isQuote(before) || isQuote(after) ? id : `'${id}'`
}
