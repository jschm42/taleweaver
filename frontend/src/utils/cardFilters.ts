/** Pure filtering and sorting helpers for Talewyrd "My cards". */
import type { CardCatalogItem, CardFilterState, CardRarity, CardSortKey } from '../types/cards'

const RARITY_RANK: Record<CardRarity, number> = {
  COMMON: 1,
  UNCOMMON: 2,
  RARE: 3,
  LEGENDARY: 4,
}

export function defaultCardFilters(): CardFilterState {
  return {
    search: '',
    kind: '',
    cost: '',
    rarity: '',
    keyword: '',
    dieCondition: 'all',
    setId: '',
    imageStyle: '',
    origin: '',
    usage: 'all',
  }
}

export function hasDieCondition(
  item: CardCatalogItem,
  condition: CardFilterState['dieCondition'],
): boolean {
  if (condition === 'all') return true
  const abilities = item.definition.abilities || []
  if (condition === 'die_min') return abilities.some((ab) => ab.die_min != null)
  if (condition === 'die_exact') return abilities.some((ab) => ab.die_exact != null)
  if (condition === 'pair') return abilities.some((ab) => Boolean(ab.pair))
  if (condition === 'sacrifice') return abilities.some((ab) => ab.trigger === 'ON_SACRIFICE')
  if (condition === 'star') return abilities.some((ab) => ab.trigger === 'ON_STAR_ROLLED')
  return true
}

function matchesSearch(item: CardCatalogItem, rawSearch: string): boolean {
  const query = rawSearch.trim().toLowerCase()
  if (!query) return true
  const def = item.definition
  return (
    def.name.toLowerCase().includes(query) ||
    def.rules_text.toLowerCase().includes(query) ||
    def.flavor.toLowerCase().includes(query)
  )
}

function matchesKeyword(item: CardCatalogItem, keyword: string): boolean {
  if (!keyword) return true
  const target = keyword.toUpperCase()
  return item.definition.keywords.some((kw) => kw.split(':', 1)[0].toUpperCase() === target)
}

function matchesUsage(item: CardCatalogItem, usage: CardFilterState['usage']): boolean {
  if (usage === 'in_deck') return item.used_in_decks.length > 0
  if (usage === 'unused') return item.used_in_decks.length === 0
  return true
}

export function cardMatchesFilters(item: CardCatalogItem, filters: CardFilterState): boolean {
  const def = item.definition
  if (!matchesSearch(item, filters.search)) return false
  if (filters.kind && def.kind !== filters.kind) return false
  if (filters.cost !== '' && String(def.cost) !== filters.cost) return false
  if (filters.rarity && def.rarity !== filters.rarity) return false
  if (!matchesKeyword(item, filters.keyword)) return false
  if (!hasDieCondition(item, filters.dieCondition)) return false
  if (filters.setId && def.set_id !== filters.setId) return false
  if (filters.imageStyle && (def.image_style || '') !== filters.imageStyle) return false
  if (filters.origin && def.origin !== filters.origin) return false
  return matchesUsage(item, filters.usage)
}

function compareCards(a: CardCatalogItem, b: CardCatalogItem, sortKey: CardSortKey): number {
  const da = a.definition
  const db = b.definition
  if (sortKey === 'name') return da.name.localeCompare(db.name)
  if (sortKey === 'kind') return da.kind.localeCompare(db.kind) || da.cost - db.cost
  if (sortKey === 'power') return b.budget.power - a.budget.power || da.name.localeCompare(db.name)
  if (sortKey === 'might') return db.might - da.might || da.name.localeCompare(db.name)
  if (sortKey === 'endurance') return db.endurance - da.endurance || da.name.localeCompare(db.name)
  if (sortKey === 'rarity') {
    return (RARITY_RANK[db.rarity] || 0) - (RARITY_RANK[da.rarity] || 0) || da.cost - db.cost
  }
  return da.cost - db.cost || da.name.localeCompare(db.name)
}

export function filterAndSortCards(
  items: CardCatalogItem[],
  filters: CardFilterState,
  sortKey: CardSortKey = 'cost',
  sortDir: 'asc' | 'desc' = 'asc',
): CardCatalogItem[] {
  const filtered = items.filter((item) => cardMatchesFilters(item, filters))
  const sign = sortDir === 'desc' ? -1 : 1
  return [...filtered].sort((a, b) => compareCards(a, b, sortKey) * sign)
}
