import { computed, ref, type ComputedRef, type Ref } from 'vue'

export interface ItemResourceConfig {
  label: string
  max: number
  current: number
  cost_per_use: number
  empty_message: string
}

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
  const maxVal = toInt(rec.max, 0)
  if (maxVal < 1) return null
  const max = Math.min(maxVal, MAX_RESOURCE_CAP)
  const currentRaw = rec.current === undefined || rec.current === null ? max : toInt(rec.current, max)
  const current = Math.max(0, Math.min(currentRaw, max))
  const costRaw = rec.cost_per_use === undefined || rec.cost_per_use === null ? 1 : toInt(rec.cost_per_use, 1)
  const costPerUse = Math.max(0, Math.min(costRaw, max))
  const label = String(rec.label || '').trim().slice(0, RESOURCE_LABEL_MAX_LEN) || DEFAULT_RESOURCE_LABEL
  const emptyMessage = String(rec.empty_message || '').trim().slice(0, RESOURCE_EMPTY_MSG_MAX_LEN)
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
  const resourceLabel = ref(DEFAULT_RESOURCE_LABEL)
  const resourceMax = ref(3)
  const resourceCurrent = ref(3)
  const resourceCostPerUse = ref(1)
  const resourceEmptyMessage = ref('')

  function syncResourceFromForm(): void {
    const normalized = normalizeItemResource(localForm.value.resource)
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
    resourceMax.value = normalized.max
    resourceCurrent.value = normalized.current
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

  const resourceSummary = computed(() => {
    if (!resourceEnabled.value) return ''
    const cfg = normalizeItemResource({
      label: resourceLabel.value,
      max: resourceMax.value,
      current: resourceCurrent.value,
      cost_per_use: resourceCostPerUse.value,
      empty_message: resourceEmptyMessage.value,
    })
    return cfg ? `${cfg.label} ${cfg.current}/${cfg.max}` : ''
  })

  function buildResourcePayload(): ItemResourceConfig | null {
    if (!resourceEnabled.value || currentItemType.value === 'CONSTRUCTABLE') return null
    return normalizeItemResource({
      label: resourceLabel.value,
      max: resourceMax.value,
      current: resourceCurrent.value,
      cost_per_use: resourceCostPerUse.value,
      empty_message: resourceEmptyMessage.value,
    })
  }

  return {
    resourceEnabled,
    resourceLabel,
    resourceMax,
    resourceCurrent,
    resourceCostPerUse,
    resourceEmptyMessage,
    resourceSummary,
    syncResourceFromForm,
    setResourceEnabled,
    buildResourcePayload,
  }
}
