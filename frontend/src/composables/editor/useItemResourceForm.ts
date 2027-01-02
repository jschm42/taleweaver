import { ref, type ComputedRef, type Ref } from 'vue'

interface ItemResourceBase {
  label: string
  cost_per_use: number
  empty_message: string
}

/** A counter of its own, or the carried pieces of the stack item `item_id`. */
export type ItemResourceConfig = ItemResourceBase & ({ max: number; current: number } | { item_id: string })

export type ResourceSource = 'counter' | 'stack'

export const DEFAULT_RESOURCE_LABEL = 'Charges'
export const MAX_RESOURCE_CAP = 9999
export const RESOURCE_LABEL_MAX_LEN = 32
export const RESOURCE_EMPTY_MSG_MAX_LEN = 300

function toInt(raw: unknown, fallback: number): number {
  if (typeof raw === 'boolean') return fallback
  const parsed = Number(raw)
  return Number.isFinite(parsed) ? Math.trunc(parsed) : fallback
}

export function normalizeItemResource(raw: unknown): ItemResourceConfig | null {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null
  const rec = raw as Record<string, unknown>
  const linkedId = String(rec.item_id || '').trim()
  const ownLabel = String(rec.label || '').trim().slice(0, RESOURCE_LABEL_MAX_LEN)
  const emptyMessage = String(rec.empty_message || '').trim().slice(0, RESOURCE_EMPTY_MSG_MAX_LEN)
  if (linkedId) {
    return {
      label: ownLabel === DEFAULT_RESOURCE_LABEL ? '' : ownLabel,
      item_id: linkedId,
      cost_per_use: Math.max(0, Math.min(toInt(rec.cost_per_use ?? 1, 1), MAX_RESOURCE_CAP)),
      empty_message: emptyMessage,
    }
  }
  const maxVal = toInt(rec.max, 0)
  if (maxVal < 1) return null
  const max = Math.min(maxVal, MAX_RESOURCE_CAP)
  const currentRaw = rec.current === undefined || rec.current === null ? max : toInt(rec.current, max)
  const current = Math.max(0, Math.min(currentRaw, max))
  const costRaw = rec.cost_per_use === undefined || rec.cost_per_use === null ? 1 : toInt(rec.cost_per_use, 1)
  const costPerUse = Math.max(0, Math.min(costRaw, max))
  const label = ownLabel || DEFAULT_RESOURCE_LABEL
  return {
    label,
    max,
    current,
    cost_per_use: costPerUse,
    empty_message: emptyMessage,
  }
}

/** Manages the optional resource (charges, ammo, fuel, durability) configuration for an item form. */
export function useItemResourceForm(
  localForm: Ref<Record<string, any>>,
  currentItemType: ComputedRef<string>,
) {
  const resourceEnabled = ref(false)
  const resourceSource = ref<ResourceSource>('counter')
  const resourceItemId = ref('')
  const resourceLabel = ref(DEFAULT_RESOURCE_LABEL)
  const resourceMax = ref(3)
  const resourceCurrent = ref(3)
  const resourceCostPerUse = ref(1)
  const resourceEmptyMessage = ref('')

  function syncResourceFromForm(): void {
    const normalized = normalizeItemResource(localForm.value.resource)
    const linked = normalized && 'item_id' in normalized ? normalized : null
    resourceSource.value = linked ? 'stack' : 'counter'
    resourceItemId.value = linked?.item_id ?? ''
    if (!normalized) {
      resourceEnabled.value = false
      resourceLabel.value = DEFAULT_RESOURCE_LABEL
      resourceMax.value = 3
      resourceCurrent.value = 3
      resourceCostPerUse.value = 1
      resourceEmptyMessage.value = ''
      return
    }
    resourceEnabled.value = true
    resourceLabel.value = normalized.label
    resourceMax.value = 'max' in normalized ? normalized.max : 3
    resourceCurrent.value = 'current' in normalized ? normalized.current : 3
    resourceCostPerUse.value = normalized.cost_per_use
    resourceEmptyMessage.value = normalized.empty_message
  }

  function setResourceEnabled(enabled: boolean): void {
    resourceEnabled.value = Boolean(enabled)
    if (enabled && resourceMax.value < 1) {
      resourceMax.value = 3
      resourceCurrent.value = 3
      resourceCostPerUse.value = 1
    }
  }

  function buildResourcePayload(): ItemResourceConfig | null {
    if (!resourceEnabled.value || currentItemType.value === 'CONSTRUCTABLE') return null
    if (resourceSource.value === 'stack' && !resourceItemId.value) return null
    return normalizeItemResource({
      label: resourceLabel.value,
      item_id: resourceSource.value === 'stack' ? resourceItemId.value : '',
      max: resourceMax.value,
      current: resourceCurrent.value,
      cost_per_use: resourceCostPerUse.value,
      empty_message: resourceEmptyMessage.value,
    })
  }

  return {
    resourceEnabled,
    resourceSource,
    resourceItemId,
    resourceLabel,
    resourceMax,
    resourceCurrent,
    resourceCostPerUse,
    resourceEmptyMessage,
    syncResourceFromForm,
    setResourceEnabled,
    buildResourcePayload,
  }
}
