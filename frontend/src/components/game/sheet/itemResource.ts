/**
 * Pure helpers for reading and formatting live item resource views on the sheet and tooltips.
 */

export interface ItemResourceView {
  label: string
  current: number
  max: number
  cost_per_use: number
  empty_message: string
  is_empty: boolean
}

export function itemResourceOf(item: unknown): ItemResourceView | null {
  if (!item || typeof item !== 'object') return null
  const rec = item as Record<string, unknown>
  const meta =
    rec.metadata_json && typeof rec.metadata_json === 'object'
      ? (rec.metadata_json as Record<string, unknown>)
      : null
  const raw =
    rec.resource && typeof rec.resource === 'object'
      ? (rec.resource as Record<string, unknown>)
      : meta?.resource && typeof meta.resource === 'object'
        ? (meta.resource as Record<string, unknown>)
        : null
  if (!raw) return null
  const maxVal = Number(raw.max)
  if (!Number.isFinite(maxVal) || maxVal < 1) return null
  const max = Math.trunc(maxVal)
  const rawCurrent = raw.current === undefined || raw.current === null ? max : Number(raw.current)
  const current = Math.max(0, Math.min(Number.isFinite(rawCurrent) ? Math.trunc(rawCurrent) : max, max))
  const rawCost = raw.cost_per_use === undefined || raw.cost_per_use === null ? 1 : Number(raw.cost_per_use)
  const cost = Math.max(0, Math.min(Number.isFinite(rawCost) ? Math.trunc(rawCost) : 1, max))
  const label = String(raw.label || '').trim() || 'Charges'
  const emptyMessage = String(raw.empty_message || '').trim()
  return {
    label,
    current,
    max,
    cost_per_use: cost,
    empty_message: emptyMessage,
    is_empty: typeof raw.is_empty === 'boolean' ? raw.is_empty : current <= 0,
  }
}

export function isResourceEmpty(item: unknown): boolean {
  const view = itemResourceOf(item)
  return Boolean(view && view.current <= 0)
}

export function formatResourceShort(item: unknown): string {
  const view = itemResourceOf(item)
  return view ? `${view.current}/${view.max}` : ''
}

export function formatResourceFull(item: unknown): string {
  const view = itemResourceOf(item)
  return view ? `${view.label}: ${view.current} / ${view.max}` : ''
}
