import { computed, ref, type ComputedRef, type Ref } from 'vue'

export interface StackPlace {
  /** Scene, container or NPC that holds some of the item. */
  at: string
  quantity: number
  hidden: boolean
}

export interface ItemStackConfig {
  quantity: number
  max: number
  places: StackPlace[]
}

export type ItemStackSettings = Omit<ItemStackConfig, 'places'>

export const MAX_STACK_QUANTITY = 999999
export const MAX_STACK_PLACES = 60

/** Things worn, wielded, opened, switched or only used as a recipe are single items. */
const UNSTACKABLE_TYPES = new Set([
  'CONSTRUCTABLE',
  'CONTAINER',
  'CONTAINER_SWITCH',
  'STATIC',
  'SWITCH',
  'TIME_SKIP',
  'WEAPON',
  'WEARABLE',
])

export const STACK_HOOK_FIELDS = [
  'on_stack_added_script',
  'on_stack_added_text',
  'on_stack_removed_script',
  'on_stack_removed_text',
  'on_stack_empty_script',
  'on_stack_empty_text',
] as const

export type StackHookFields = Record<(typeof STACK_HOOK_FIELDS)[number], string>

/** The trigger fields of an item, read from the first source that has them. */
export function stackHookValues(...sources: unknown[]): StackHookFields {
  const read = (field: string): string => {
    const source = sources.find((entry) => (entry as Record<string, unknown> | null)?.[field])
    return source ? String((source as Record<string, unknown>)[field]).trim() : ''
  }
  return Object.fromEntries(STACK_HOOK_FIELDS.map((field) => [field, read(field)])) as StackHookFields
}

/** A whole number between `min` and `max`; anything else counts as `min`. */
export function toStackCount(raw: unknown, min: number, max = MAX_STACK_QUANTITY): number {
  const parsed = Math.trunc(Number(raw))
  return Number.isFinite(parsed) ? Math.max(min, Math.min(parsed, max)) : min
}

export function canStack(itemType: string): boolean {
  return !UNSTACKABLE_TYPES.has(String(itemType || '').toUpperCase())
}

function normalizePlaces(raw: unknown): StackPlace[] {
  if (!Array.isArray(raw)) return []
  return raw
    .filter((place) => place && typeof place === 'object' && String(place.at || '').trim())
    .slice(0, MAX_STACK_PLACES)
    .map((place) => ({
      at: String(place.at).trim(),
      quantity: toStackCount(place.quantity ?? 1, 1),
      hidden: Boolean(place.hidden),
    }))
}

export function normalizeItemStack(raw: unknown): ItemStackConfig | null {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null
  const stack = raw as Record<string, unknown>
  if (!Object.keys(stack).length) return null
  const max = toStackCount(stack.max, 0)
  const quantity = toStackCount(stack.quantity ?? 1, 1)
  return { quantity: max ? Math.min(quantity, max) : quantity, max, places: normalizePlaces(stack.places) }
}

/** Manages the optional quantity of an item and its carry limit. */
export function useItemStackForm(localForm: Ref<Record<string, any>>, currentItemType: ComputedRef<string>) {
  const stackEnabled = ref(false)
  const stackForm = ref<ItemStackConfig>({ quantity: 1, max: 0, places: [] })
  const stackSupported = computed(() => canStack(currentItemType.value))

  function syncStackFromForm(): void {
    const stack = normalizeItemStack(localForm.value.stack)
    stackEnabled.value = stack !== null
    stackForm.value = stack ?? { quantity: 1, max: 0, places: [] }
  }

  function setStackEnabled(enabled: boolean): void {
    stackEnabled.value = Boolean(enabled)
  }

  /** Without `places`: those belong to the scenes, containers and characters (HeldStacksSection). */
  function buildStackPayload(): ItemStackSettings | null {
    const stack = stackEnabled.value && stackSupported.value ? normalizeItemStack(stackForm.value) : null
    return stack && { quantity: stack.quantity, max: stack.max }
  }

  return { stackEnabled, stackForm, stackSupported, syncStackFromForm, setStackEnabled, buildStackPayload }
}
