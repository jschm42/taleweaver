/** Card library contract: mirrors `backend/api/routes/cards_library_api.py`. */
import type {
  CardDefinition,
  CardKind,
  CardRarity,
  DeckValidationResult,
  DieDefinition,
  RulesVariant,
} from '@/types/cards'
import type { ImportPlan, ImportResult, PackageMeta } from '@/types/cardPackages'

export type LibraryPackageKind = 'deck' | 'cards'

/** One card of a listed package; enough for filters, not for showing the card. */
export interface LibraryCardSummary {
  name: string
  kind: CardKind
  cost: number
  rarity: CardRarity
  count: number
  /** A card of the base set: part of the deck, not of the package. */
  base: boolean
}

/** A listed package with the player's install state. */
export interface LibraryPackage {
  id: string
  kind: LibraryPackageKind
  slug: string
  title: string
  teaser: string
  version: string
  author: string
  language: string
  license: string
  age_rating: number | null
  content_warnings: string[]
  size_bytes: number
  variant: RulesVariant | null
  cards: LibraryCardSummary[]
  cover_url: string | null
  installed: boolean
  /** Null for the player's own originals. */
  installed_version: string | null
  update_available: boolean
  /** How many of the packed cards are already in the collection. */
  owned_cards: number
  deck_id: string | null
}

export interface CardLibraryCatalog {
  source_id: string
  name: string
  description: string
  /** The source did not answer; this is the last known copy. */
  stale: boolean
  packages: LibraryPackage[]
  rating_hidden: number
  max_age_rating: number
}

export interface LibraryPackageCard {
  definition: CardDefinition
  count: number
  base: boolean
}

/** Everything in one package, loaded when its details are opened. */
export interface LibraryPackageDetails {
  package: PackageMeta & { origin_id: string; language: string; content_warnings: string[] }
  cards: LibraryPackageCard[]
  deck: {
    variant: RulesVariant
    dice_bag: DieDefinition[]
    validation: DeckValidationResult
  } | null
}

/** A newer release of an installed deck or card; `id` is its id in the collection. */
export interface LibraryUpdate {
  id: string
  source_id: string
  package_id: string
  title: string
  version: string
  installed_version: string
  /** The player changed it since it was installed. */
  edited: boolean
}

export interface LibraryUpdates {
  decks: LibraryUpdate[]
  cards: LibraryUpdate[]
}

/** A package the library dialog opens right away. */
export interface LibraryTarget {
  source_id: string
  package_id: string
}

/** Either the package is installed, or the player has to confirm the plan first. */
export type LibraryInstallAnswer =
  | { result: ImportResult; plan: null }
  | { result: null; plan: ImportPlan }

export interface CardLibraryFilters {
  search: string
  kind: CardKind | ''
  rarity: CardRarity | ''
  variant: RulesVariant | ''
  language: string
  installedOnly: boolean
}
