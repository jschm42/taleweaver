/**
 * Buzz's hint as the player reads and hears it.
 *
 * Hints come from walkthroughs, which are written for the Game Master and name things by id:
 * `##ID`, `@ID`, bare ids (`CRASH_POD`) or `Name (ID)`. Players only ever see names.
 */
import { entityRefName, knownEntityName } from './entityRefs'

// [[ITEM:ID|Label]] | ##ID, @##ID | @ID | bare upper-case word
const TOKEN =
  /\[\[ITEM:([A-Z0-9_]+)\|([^\]]+)\]\]|@?##([A-Za-z0-9_-]+)|(?<!\w)@([A-Z][A-Z0-9_]+)(?![a-z])|\b([A-Z][A-Z0-9_]+)\b/g

/** Bare words are only ids when the session knows them or they are spelled like one. */
function bareIdName(word: string, before: string): string | undefined {
  // A quoted word is something the player types or reads, such as a password.
  if (/['"‘“`]$/.test(before)) return undefined
  return knownEntityName(word) || (word.includes('_') ? entityRefName(word) : undefined)
}

/** "Refrigerator (##FRIDGE)": the text already names the entity, so the bracket adds nothing. */
function repeatsName(before: string, after: string, label: string): boolean {
  if (!before.endsWith('(') || !after.startsWith(')')) return false
  const named = before.slice(0, -1).replace(/['"’”\s]+$/, '')
  return named.toLowerCase().endsWith(label.toLowerCase())
}

export function hintText(content: string): string {
  let shown = ''
  let position = 0

  for (const match of content.matchAll(TOKEN)) {
    const [token, itemId, itemLabel, tagged, mentioned, bare] = match
    const before = content.slice(position, match.index)
    const end = match.index + token.length
    const id = itemId || tagged || mentioned || bare || ''
    const label = bare ? bareIdName(bare, before) : itemLabel?.trim() || entityRefName(id)
    if (!label) continue

    position = end
    if (repeatsName(shown + before, content.slice(end), label)) {
      shown += before.replace(/\s*\($/, '')
      position = end + 1
      continue
    }
    shown += before + label
  }

  return shown + content.slice(position)
}
