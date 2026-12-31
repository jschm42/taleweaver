/**
 * Registry of the editor pages for the assistant: what each page is about when no element on it
 * registered itself. A page with `settings` edits the adventure's own fields, so those go along
 * in full, together with the unsaved ones.
 */
import type { RouteLocationNormalizedLoaded } from 'vue-router'
import type { EditorContext } from '@/composables/editor/editorContext'
import type { AssistantPage, AssistantTargetType } from '@/composables/editor/assistant/assistantPages'

interface PageEntry {
  label: string
  settings?: boolean
}

export const ASSISTANT_PAGES: Record<string, PageEntry> = {
  world: { label: 'Overview', settings: true },
  sequences: { label: 'Chapters', settings: true },
  quest: { label: 'Side quests' },
  awards: { label: 'Awards' },
  map: { label: 'Map' },
  regions: { label: 'Regions' },
  scenes: { label: 'Scenes' },
  inhabitants: { label: 'Characters' },
  items: { label: 'Items' },
  protagonist: { label: 'Protagonist' },
  scripts: { label: 'Scripts', settings: true },
  triggers: { label: 'Trigger overview' },
  time: { label: 'Time & pacing', settings: true },
  status_effects: { label: 'Status effects', settings: true },
  memory: { label: 'Memory', settings: true },
  conversations: { label: 'NPC conversations', settings: true },
  features: { label: 'Features & token budget', settings: true },
  dynamic: { label: 'Dynamic generator', settings: true },
  visuals: { label: 'Visual style', settings: true },
  tone: { label: 'Tone', settings: true },
  audio: { label: 'Audio' },
  cutscenes: { label: 'Cut-scenes' },
  advanced: { label: 'Advanced', settings: true },
  validation: { label: 'Validation' },
}

type Named = { id?: unknown; name?: unknown; label?: unknown }

function nameOf(rows: unknown, id: string): string {
  const row = (Array.isArray(rows) ? (rows as Named[]) : []).find((entry) => String(entry.id) === id)
  return String(row?.name || row?.label || id)
}

/** The page the route shows, for everything that has no open form. */
export function routePage(editor: EditorContext, route: RouteLocationNormalizedLoaded): AssistantPage {
  const param = (key: string): string => String(route.params[key] ?? '')
  if (route.name === 'adventure-editor-scene') {
    const id = param('sceneId')
    return { page: 'scene', label: `Scene: ${nameOf(editor.debugData?.scenes, id)}`, targetType: 'scene', targetId: id }
  }
  if (route.name === 'adventure-editor-exit') {
    const id = param('exitId')
    return { page: 'exit', label: `Exit: ${nameOf(editor.debugData?.exits, id)}`, targetType: 'exit', targetId: id }
  }
  if (route.name === 'adventure-editor-region-build') {
    const id = param('sectionId')
    const regions = editor.debugData?.adventure?.world_sections
    return { page: 'region-builder', label: `Region Builder: ${nameOf(regions, id)}`, targetType: 'section', targetId: id }
  }
  const key = String(editor.activeTab)
  const entry = ASSISTANT_PAGES[key]
  return { page: key, label: entry?.label ?? key, targetType: entry?.settings ? 'adventure' : undefined }
}

const ELEMENT_LISTS: Partial<Record<AssistantTargetType, (editor: EditorContext) => unknown>> = {
  scene: (editor) => editor.debugData?.scenes,
  exit: (editor) => editor.debugData?.exits,
  npc: (editor) => editor.debugData?.npcs,
  object: (editor) => editor.debugData?.objects,
  sequence: (editor) => editor.debugData?.adventure?.sequences,
  protagonist: (editor) => editor.debugData?.adventure?.character_presets,
}

/** Stored values of the element a page shows; the adventure's own fields for everything else. */
export function elementOf(editor: EditorContext, page: AssistantPage): Record<string, unknown> {
  const rows = page.targetType && ELEMENT_LISTS[page.targetType]?.(editor)
  if (!Array.isArray(rows)) return editor.debugData?.adventure ?? {}
  return (rows as Named[]).find((row) => String(row.id) === page.targetId) as Record<string, unknown> ?? {}
}
