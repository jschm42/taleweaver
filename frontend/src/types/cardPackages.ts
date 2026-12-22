/** Types of `.cardz` / `.deckz` packages (`/api/cards/import`, `/api/cards/export`). */
import type {
  CardCatalogItem,
  CardDefinition,
  DeckValidationResult,
  RulesVariant,
} from '@/types/cards'

export type { CardCatalogItem }

export interface ContentCreditFields {
  author: string
  copyright: string
  license: string
  license_url: string
}

/** What the exporting player says about a package. */
export interface PackageMeta extends ContentCreditFields {
  title: string
  description: string
  release: string
  /** 0, 6, 12, 16 or 18; null = not rated. */
  age_rating: number | null
}

export type ImportAction = 'add' | 'keep' | 'update' | 'copy'

export interface ImportChoice {
  status: 'new' | 'same' | 'update' | 'conflict'
  options: ImportAction[]
  default: ImportAction
  current_release: string | null
}

export interface ImportCard extends ImportChoice {
  /** The card's id inside the package. */
  card_id: string
  definition: CardDefinition
  /** A small data URL; images are only stored after confirming. */
  thumbnail: string | null
  overpowered: boolean
}

export interface ImportDeck extends ImportChoice {
  name: string
  variant: RulesVariant
  validation: DeckValidationResult
}

/** A card of the base set in the deck. It is not in the file, but its picture may be. */
export interface ImportCoreCard {
  card_id: string
  name: string
  count: number
  thumbnail: string | null
  /** The player has no picture of this card yet and gets the one from the file. */
  takes_picture: boolean
}

export interface ImportPlan {
  import_id: string
  kind: 'cards' | 'deck'
  package: PackageMeta & {
    origin_id: string
    language: string
    content_warnings: string[]
  }
  cover: string | null
  cards: ImportCard[]
  deck: ImportDeck | null
  core_cards: ImportCoreCard[]
  warnings: string[]
}

export interface ImportDecisions {
  cards: Record<string, ImportAction>
  deck: ImportAction | null
}

export interface ImportResult {
  added: number
  updated: number
  kept: number
  /** Core cards that got their picture from the file. */
  pictures: number
  deck_id: string | null
  deck_action: ImportAction | null
}
