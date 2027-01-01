/** Pool NPCs: templates that never appear themselves, only the copies scripts put into scenes (docs/specs/npc_pool.md). */

export interface PoolNpcFields {
  is_template: boolean
}

type PoolNpcSource = { is_template?: boolean | null; metadata_json?: { is_template?: boolean | null } | null } | null | undefined

/** The editor payload names the flag directly; library and import rows keep it in the metadata. */
export function isPoolNpc(npc: PoolNpcSource): boolean {
  return (npc?.is_template ?? npc?.metadata_json?.is_template) === true
}

/** Form values (every entity type has them; only NPCs show the toggle). */
export function poolNpcFields(npc?: PoolNpcSource): PoolNpcFields {
  return { is_template: isPoolNpc(npc) }
}
