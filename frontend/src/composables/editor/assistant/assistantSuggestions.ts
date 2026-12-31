/**
 * Suggested messages under the input: findings of the open page first, then a fixed catalog per
 * page type. A new page type gets its entry in CATALOG, else the general suggestions show.
 */
import type { ValidationFinding } from '@/services/adventureService'

export interface Suggestion {
  label: string
  message: string
}

type Element = Record<string, unknown>
interface CatalogEntry extends Suggestion {
  /** Only shown when it fits the element (stored and unsaved values). */
  when?: (element: Element) => boolean
}

const MAX_SUGGESTIONS = 4
const MAX_FINDINGS = 2
const LABEL_LENGTH = 44

const isEmpty = (value: unknown): boolean =>
  value === null || value === undefined || value === '' || (Array.isArray(value) && value.length === 0)
const lacks = (...fields: string[]) => (element: Element): boolean => fields.every((field) => isEmpty(element[field]))
const has = (...fields: string[]) => (element: Element): boolean => fields.some((field) => !isEmpty(element[field]) && element[field] !== false)

/** Label and message are the same text unless the message says more. */
const entry = (label: string, message = `${label}.`, when?: CatalogEntry['when']): CatalogEntry => ({ label, message, when })

const LOCKS = ['is_locked', 'locked', 'code_to_unlock', 'item_to_unlock', 'rule_to_unlock', 'unlock_expression']

const CATALOG: Record<string, CatalogEntry[]> = {
  npc: [
    entry('Give this character a goal', 'Give this character a goal that fits the story.', lacks('goal')),
    entry('Give this character a relation', 'Give this character a relation to another character of the adventure.', lacks('relations')),
    entry('Write a greeting dialogue', 'Write a short greeting dialogue with two or three choices for this character.', lacks('on_interact_script')),
    entry('Where does this character matter?', 'Where in the story does this character matter, and what is missing?'),
    entry('Create a home for this character', 'Create a home for this character: a new scene connected to where the character is now.'),
    entry('Suggest topics to overhear', 'Suggest conversation topics the player can overhear from this character.', lacks('conversation_topics')),
    entry('Sharpen the personality', 'Make the personality of this character more distinct.'),
    entry('Improve the description', 'Make the description of this character more vivid.'),
  ],
  object: [
    entry('Write the text to read', 'Write the text the player reads on this item.', (e) => e.item_type === 'READABLE' && isEmpty(e.text_log_content)),
    entry('Lock this container', 'Lock this container and hide a fair way to open it in the adventure.', (e) => String(e.item_type).startsWith('CONTAINER') && lacks(...LOCKS)(e)),
    entry('Where is this item used?', 'Where in the adventure is this item used?'),
    entry('Make it part of a puzzle', 'Suggest how this item can become part of a small puzzle.'),
    entry('Improve the description', 'Make the description of this item more vivid.'),
  ],
  scene: [
    entry('Furnish this room', 'Furnish this room: add decorative objects that fit.', lacks('decorative_objects')),
    entry('Add a character who fits here', 'Create a character who fits into this scene.'),
    entry('Add a room next door', 'Create a new scene that is connected to this one and fits here.'),
    entry('Hide something to find', 'Create a hidden item in this scene and a fair hint to it.'),
    entry('What can the player do here?', 'What can the player do in this scene, and what is missing?'),
    entry('Improve the description', 'Make the description of this scene more atmospheric.'),
  ],
  exit: [
    entry('How does this exit open?', 'How does the player open this exit? Follow the whole chain.', has(...LOCKS)),
    entry('Lock this exit', 'Lock this exit and give the player a fair way to open it.', lacks(...LOCKS)),
    entry('Say something on the way', 'Write a short text the player sees when using this exit.', lacks('on_exit_used_text', 'on_exit_used_script')),
    entry('Improve the label', 'Suggest a better label for this exit.'),
    entry('Can the player miss it?', 'Can the player miss this exit, and does anything point to it?'),
  ],
  hero: [
    entry('Give this hero a motive', 'Give this playable character a personal motive for this story.', lacks('goal')),
    entry('Write a background', 'Write a short background for this playable character that fits the adventure.'),
    entry('Do the stats fit?', 'Do the stats of this playable character fit the role and the adventure?'),
    entry('Sharpen the personality', 'Make the personality of this playable character more distinct.'),
  ],
  chapter: [
    entry('Write the walkthrough', 'Write the Game Master walkthrough of this chapter.', lacks('walkthrough')),
    entry('Add a secret for the GM', 'Write a GM brief with the truth behind this chapter.', lacks('gm_brief')),
    entry('Add a side quest', 'Create a side quest that fits into this chapter.'),
    entry('Check for dead ends', 'Can the player get stuck in this chapter? Follow the way to its end.'),
    entry('Write an opening text', 'Write the text that opens this chapter.', lacks('on_start_sequence_text', 'on_start_sequence_script')),
    entry('Improve the description', 'Improve the description of this chapter without giving anything away.'),
    entry('Is the goal clear?', 'Does the player always know what to do in this chapter?'),
  ],
  quest: [
    entry('How is this quest solved?', 'How does the player solve this quest, step by step?'),
    entry('What belongs to this quest?', 'Which characters, items and scenes belong to this quest?'),
    entry('Is the reward fair?', 'Is the reward of this quest fair compared to the others?'),
  ],
  region: [
    entry('Add a scene here', 'Create a new scene in this region and connect it to a scene that fits.', (e) => e.status !== 'stub'),
    entry('What is missing in this region?', 'What is missing in this region to make it worth exploring?'),
    entry('Ideas for new scenes', 'Suggest three scenes that would fit into this region.'),
    entry('Who lives here?', 'Which characters are in this region, and who is missing?'),
  ],
  script: [
    entry('Explain this script', 'Explain in plain words what this script does and when it runs.'),
    entry('Look for mistakes', 'Check this script for mistakes and cases it does not handle.'),
    entry('What does it depend on?', 'Which variables, items and other scripts does this script depend on?'),
  ],
  cutscene: [
    entry('Judge the pacing', 'Judge the pacing of this cut-scene and suggest a better order.'),
    entry('Does it fit the story?', 'Does this cut-scene fit the story, and does it give too much away?'),
    entry('Ideas for one more slide', 'Suggest one more slide for this cut-scene.'),
  ],
  world: [
    entry('Write a teaser', 'Write a teaser for this adventure.', lacks('teaser')),
    entry('Write the premise', 'Write the premise for the Game Master from the plot.', lacks('premise')),
    entry('What is the weakest point?', 'What is the weakest point of this adventure, and how can I fix it?'),
    entry('Improve the teaser', 'Suggest a stronger teaser.', has('teaser')),
    entry('What is unfinished?', 'Which parts of this adventure look unfinished?'),
  ],
  validation: [
    entry('What should I fix first?', 'Which of the current findings should I fix first, and why?'),
    entry('Can the player get stuck?', 'Is there a place where the player can get stuck?'),
    entry('What is unfinished?', 'Which parts of this adventure look unfinished?'),
  ],
}

const GENERAL: CatalogEntry[] = [
  entry('What can I do on this page?', 'What is this editor page for, and what should I set for this adventure?'),
  entry('What can be improved?', 'What would you improve on this page for this adventure?'),
  entry('What is unfinished?', 'Which parts of this adventure look unfinished?'),
]

function shortened(text: string): string {
  return text.length <= LABEL_LENGTH ? text : `${text.slice(0, LABEL_LENGTH - 1).trimEnd()}…`
}

export function findingMessage(findings: string[]): string {
  return findings.length === 1
    ? `Fix this validator finding: ${findings[0]}`
    : `Fix these validator findings:\n${findings.map((text) => `- ${text}`).join('\n')}`
}

export function suggestionsFor(page: string, element: Element, findings: ValidationFinding[]): Suggestion[] {
  const fixes = findings.slice(0, MAX_FINDINGS).map(({ message }) => ({
    label: shortened(`Fix: ${message}`),
    message: findingMessage([message]),
  }))
  const catalog = (CATALOG[page] ?? GENERAL)
    .filter((candidate) => candidate.when?.(element) ?? true)
    .map(({ label, message }) => ({ label, message }))
  return [...fixes, ...catalog].slice(0, MAX_SUGGESTIONS)
}
