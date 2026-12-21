/** Import plan and export helpers for `.cardz` and `.deckz` packages. */
import type {
  CardCatalogItem,
  ImportAction,
  ImportChoice,
  ImportDecisions,
  ImportPlan,
  ImportResult,
} from '@/types/cardPackages'

export const PACKAGE_ACCEPT = '.cardz,.deckz'
export const MAX_PACKAGE_BYTES = 50 * 1024 * 1024

const STATUS_LABEL: Record<ImportChoice['status'], string> = {
  new: 'New',
  same: 'Already yours',
  update: 'Update',
  conflict: 'Changed by you',
}

export function statusLabel(item: ImportChoice): string {
  return STATUS_LABEL[item.status]
}

const ACTION_LABEL: Record<ImportAction, string> = {
  add: 'Add',
  keep: 'Keep mine',
  update: 'Update mine',
  copy: 'Add as a copy',
}

export function actionOptions(item: ImportChoice): { value: ImportAction; label: string }[] {
  return item.options.map((value) => ({ value, label: ACTION_LABEL[value] }))
}

/** The preselected answers: the server's defaults for everything with a choice. */
export function initialDecisions(plan: ImportPlan): ImportDecisions {
  return {
    cards: Object.fromEntries(
      plan.cards
        .filter((card) => card.options.length > 1)
        .map((card) => [card.card_id, card.default]),
    ),
    deck: plan.deck && plan.deck.options.length > 1 ? plan.deck.default : null,
  }
}

/** False when confirming would leave the collection as it is. */
export function changesCollection(plan: ImportPlan, decisions: ImportDecisions): boolean {
  const actions = plan.cards.map((card) => decisions.cards[card.card_id] ?? card.default)
  if (plan.deck) actions.push(decisions.deck ?? plan.deck.default)
  return actions.some((action) => action !== 'keep') || plan.core_cards.some((card) => card.takes_picture)
}

function cards(count: number): string {
  return `${count} card${count === 1 ? '' : 's'}`
}

export function resultText(result: ImportResult): string {
  const parts = []
  if (result.added > 0) parts.push(`${cards(result.added)} added`)
  if (result.updated > 0) parts.push(`${cards(result.updated)} updated`)
  if (result.deck_action === 'update') parts.push('deck updated')
  else if (result.deck_action && result.deck_action !== 'keep') parts.push('deck added')
  if (result.pictures > 0) parts.push(`${result.pictures} picture${result.pictures === 1 ? '' : 's'} added`)
  return parts.length > 0 ? `Import finished: ${parts.join(', ')}.` : 'Nothing was changed.'
}

/**
 * Cards by somebody else that do not allow sharing: without a license all rights are reserved.
 * `names` are the names the player goes by.
 */
export function restrictedCards(items: CardCatalogItem[], names: string[]): CardCatalogItem[] {
  const own = new Set(names.map((name) => name.trim().toLowerCase()).filter(Boolean))
  return items.filter(({ readonly, definition }) => {
    const author = (definition.author || '').trim().toLowerCase()
    const license = (definition.license || '').trim().toLowerCase()
    if (readonly || !author || own.has(author)) return false
    return !license || license === 'all rights reserved'
  })
}
