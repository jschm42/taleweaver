/** Shapes shared by the character page panels (`components/editor/protagonist/`). */

export type { ReferenceOption } from '@/components/editor/EntityReferenceCombobox.vue'

/** Where an item created from a character page goes: an equipment slot or the inventory. */
export type CreateItemTarget = { type: 'equipment' | 'inventory'; key?: string; index?: number }
