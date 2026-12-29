import { getFilteredCommands, type GameCommand } from '@/utils/commands'

export interface AutocompleteContext {
  entities?: Array<{ id?: string; name?: string; entity_type?: string; item_type?: string }>
  inventory?: Array<{ id?: string; name?: string; item_type?: string }>
  exits?: Array<{ label?: string; to_scene_label?: string }>
  sheet?: { talents?: Array<{ id?: string; name?: string }> } | null
}

export interface TabCompletionResult {
  nextText: string
  candidates: GameCommand[]
}

function longestCommonPrefix(values: string[]): string {
  if (values.length === 0) return ''
  let prefix = values[0]
  for (let i = 1; i < values.length; i++) {
    const cur = values[i]
    let j = 0
    while (j < prefix.length && j < cur.length && prefix[j].toLowerCase() === cur[j].toLowerCase()) {
      j++
    }
    prefix = prefix.slice(0, j)
    if (!prefix) break
  }
  return prefix
}

function uniqueNames(items: Array<{ name?: string; label?: string; to_scene_label?: string }>): string[] {
  const seen = new Set<string>()
  const result: string[] = []
  for (const item of items) {
    const val = (item.name || item.to_scene_label || item.label || '').trim()
    if (!val) continue
    const key = val.toLowerCase()
    if (!seen.has(key)) {
      seen.add(key)
      result.push(val)
    }
  }
  return result
}

function candidatesForCommand(cmd: string, prefixBeforeArg: string, ctx: AutocompleteContext): string[] {
  const entities = ctx.entities || []
  const inventory = ctx.inventory || []
  const exits = ctx.exits || []

  if (/\s+(?:with|using)\s+$/i.test(prefixBeforeArg) || /\|\s*$/.test(prefixBeforeArg)) {
    return uniqueNames(inventory)
  }
  if (/\s+to\s+$/i.test(prefixBeforeArg)) {
    return uniqueNames(entities.filter((e) => e.entity_type === 'NPC'))
  }
  if (/\s+in(?:to)?\s+$/i.test(prefixBeforeArg)) {
    return uniqueNames(entities.filter((e) => e.item_type === 'CONTAINER'))
  }

  switch (cmd) {
    case '/open':
      return uniqueNames([
        ...entities.filter((e) => e.item_type === 'CONTAINER'),
        ...exits.map((ex) => ({ name: ex.to_scene_label || ex.label })),
      ])
    case '/unlock':
      return uniqueNames([
        ...exits.map((ex) => ({ name: ex.to_scene_label || ex.label })),
        ...entities.filter((e) => e.item_type === 'CONTAINER'),
      ])
    case '/go':
    case '/move':
    case '/walk':
      return uniqueNames(exits.map((ex) => ({ name: ex.to_scene_label || ex.label })))
    case '/take':
    case '/read':
      return uniqueNames(entities.filter((e) => e.entity_type === 'OBJECT'))
    case '/equip':
    case '/unequip':
    case '/consume':
    case '/use':
    case '/give':
    case '/put':
      return uniqueNames(inventory)
    case '/say':
    case '/greet':
    case '/recruit':
    case '/attack':
      return uniqueNames(entities.filter((e) => e.entity_type === 'NPC'))
    case '/talent':
      return uniqueNames(ctx.sheet?.talents || [])
    default:
      return []
  }
}

function splitCommandAndArg(input: string): { cmd: string; prefix: string; fragment: string } | null {
  const spaceIdx = input.indexOf(' ')
  if (spaceIdx === -1) return null
  const cmd = input.slice(0, spaceIdx).toLowerCase()
  const rest = input.slice(spaceIdx + 1)
  const sepMatch = rest.match(/^(.*?(?:\s+(?:with|using|to|in|into)\s+|\s*\|\s*))(.*)$/i)
  if (sepMatch) {
    return {
      cmd,
      prefix: input.slice(0, spaceIdx + 1) + sepMatch[1],
      fragment: sepMatch[2],
    }
  }
  return {
    cmd,
    prefix: input.slice(0, spaceIdx + 1),
    fragment: rest,
  }
}

function matchCandidates(pool: string[], fragment: string): string[] {
  const q = fragment.trim().toLowerCase()
  if (!q) return pool
  const starts = pool.filter((item) => item.toLowerCase().startsWith(q))
  if (starts.length > 0) return starts
  return pool.filter((item) => item.toLowerCase().includes(q))
}

export function getArgumentCandidates(input: string, ctx: AutocompleteContext): GameCommand[] {
  const parsed = splitCommandAndArg(input)
  if (!parsed) return []
  const pool = candidatesForCommand(parsed.cmd, parsed.prefix, ctx)
  const matches = matchCandidates(pool, parsed.fragment)
  return matches.map((name) => ({
    id: `${parsed.prefix}${name}`,
    label: name,
    description: `${parsed.cmd} target`,
    category: 'game' as const,
  }))
}

export function completeChatInput(
  input: string,
  ctx: AutocompleteContext,
  debugEnabled: boolean
): TabCompletionResult | null {
  if (!input.startsWith('/')) return null

  const parsed = splitCommandAndArg(input)
  if (!parsed) {
    const q = input.toLowerCase()
    const commands = getFilteredCommands(input, debugEnabled)
    const starts = commands.filter((c) => c.id.toLowerCase().startsWith(q))
    const matches = starts.length > 0 ? starts : commands
    if (matches.length === 0) return null
    if (matches.length === 1) {
      return { nextText: `${matches[0].id} `, candidates: [] }
    }
    const lcp = longestCommonPrefix(matches.map((m) => m.id))
    return {
      nextText: lcp.length > input.length ? lcp : input,
      candidates: matches,
    }
  }

  const argCandidates = getArgumentCandidates(input, ctx)
  if (argCandidates.length === 0) return null
  if (argCandidates.length === 1) {
    return { nextText: argCandidates[0].id, candidates: [] }
  }
  const lcp = longestCommonPrefix(argCandidates.map((c) => c.label))
  const nextText =
    lcp.length > parsed.fragment.trim().length ? `${parsed.prefix}${lcp}` : input
  return { nextText, candidates: argCandidates }
}
