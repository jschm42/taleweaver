/** Sorting of a table by one column; pairs with `UiSortHeader`. */
import { computed, ref, type ComputedRef } from 'vue'

export interface TableSort<Row, K extends string> {
  sorted: ComputedRef<Row[]>
  /** Sorts by the column, or turns the order around when it is already sorted by it. */
  sortBy: (key: K) => void
  /** Order of the column, `null` when the table is sorted by another one. */
  orderOf: (key: K) => 'ascending' | 'descending' | null
}

function compare(a: string | number, b: string | number): number {
  return typeof a === 'number' && typeof b === 'number' ? a - b : String(a).localeCompare(String(b))
}

export function useTableSort<K extends string, Row extends Record<K, string | number>>(
  rows: () => Row[],
  initial: K,
): TableSort<Row, K> {
  const sortKey = ref(initial) as { value: K }
  const ascending = ref(true)
  const sorted = computed(() => {
    const direction = ascending.value ? 1 : -1
    return [...rows()].sort((a, b) => direction * compare(a[sortKey.value], b[sortKey.value]) || compare(a[initial], b[initial]))
  })

  function sortBy(key: K): void {
    ascending.value = sortKey.value === key ? !ascending.value : true
    sortKey.value = key
  }

  function orderOf(key: K): 'ascending' | 'descending' | null {
    if (sortKey.value !== key) return null
    return ascending.value ? 'ascending' : 'descending'
  }

  return { sorted, sortBy, orderOf }
}
