/** Filters and labels of the card library browser. */
import type { CardLibraryFilters, LibraryPackage, LibraryPackageKind } from '@/types/cardLibrary'

export function defaultLibraryFilters(): CardLibraryFilters {
  return { search: '', kind: '', rarity: '', variant: '', language: '', installedOnly: false }
}

function matchesSearch(item: LibraryPackage, search: string): boolean {
  const wanted = search.trim().toLowerCase()
  if (!wanted) return true
  const texts = [item.title, item.teaser, item.author, ...item.cards.map((card) => card.name)]
  return texts.some((text) => text.toLowerCase().includes(wanted))
}

/** Packages of one tab; kind and rarity match when one card of the package has both. */
export function filterPackages(
  packages: LibraryPackage[],
  tab: LibraryPackageKind,
  filters: CardLibraryFilters,
): LibraryPackage[] {
  return packages.filter((item) => {
    if (item.kind !== tab) return false
    if (filters.installedOnly && !item.installed) return false
    if (filters.language && item.language !== filters.language) return false
    // Card packs have no variant.
    if (tab === 'deck' && filters.variant && item.variant !== filters.variant) return false
    const hasCard = item.cards.some(
      (card) =>
        (!filters.kind || card.kind === filters.kind) &&
        (!filters.rarity || card.rarity === filters.rarity),
    )
    if ((filters.kind || filters.rarity) && !hasCard) return false
    return matchesSearch(item, filters.search)
  })
}

export function packageLanguages(packages: LibraryPackage[]): string[] {
  return [...new Set(packages.map((item) => item.language).filter(Boolean))].sort()
}

/** For example "Quick deck, 15 cards". */
export function packageSummary(item: LibraryPackage): string {
  const total = item.cards.reduce((sum, card) => sum + card.count, 0)
  const cards = `${total} card${total === 1 ? '' : 's'}`
  if (item.kind === 'cards') return cards
  return `${item.variant === 'quick' ? 'Quick' : 'Standard'} deck, ${cards}`
}

/** What the player already has of a package, or an empty text. */
export function ownedText(item: LibraryPackage): string {
  if (item.update_available) return `You have version ${item.installed_version}`
  if (item.installed || item.owned_cards === 0) return ''
  const packed = item.cards.filter((card) => !card.base).length
  return `${item.owned_cards} of ${packed} cards are already yours`
}
