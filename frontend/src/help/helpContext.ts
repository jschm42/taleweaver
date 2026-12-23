/**
 * Context tags that make help articles situation-aware. The game view derives the active tags
 * from its state (`combat`, `auto-play`, `dialogue`, ...) and the help page lists the matching
 * articles first under "Relevant now". Articles declare the tags in their frontmatter
 * (`contexts: [combat, ...]`).
 */

export interface HelpContextState {
  combat?: boolean
  agentActive?: boolean
  dialogue?: boolean
  inventory?: boolean
  quests?: boolean
  mechanics?: boolean
}

export interface HelpContextDefinition {
  id: string
  label: string
}

export const HELP_CONTEXTS: readonly HelpContextDefinition[] = [
  { id: 'game', label: 'In play' },
  { id: 'combat', label: 'Combat' },
  { id: 'auto-play', label: 'Auto-Play' },
  { id: 'dialogue', label: 'Dialogue' },
  { id: 'inventory', label: 'Inventory' },
  { id: 'quests', label: 'Quests' },
  { id: 'mechanics', label: 'Rules & dice' },
  { id: 'settings', label: 'Settings' },
  { id: 'talewyrd', label: 'TaleClash' },
  { id: 'portal', label: 'Adventure library' },
]

/** Returns the active context tags in a stable order (most specific first). */
export function activeHelpContexts(state: HelpContextState): string[] {
  const active: string[] = []
  if (state.combat) active.push('combat')
  if (state.agentActive) active.push('auto-play')
  if (state.dialogue) active.push('dialogue')
  if (state.inventory) active.push('inventory')
  if (state.quests) active.push('quests')
  if (state.mechanics) active.push('mechanics')
  return active
}

/** Context tags other than the game-state ones, used by the portal and settings pages. */
export function portalHelpContexts(section: string | null | undefined): string[] {
  if (section === 'talewyrd') return ['talewyrd']
  return ['portal']
}

export function settingsHelpContexts(): string[] {
  return ['settings']
}
