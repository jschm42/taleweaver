/** Shared view models for the PixiJS Talewyrd tabletop arena. */
import type { CardRarity, DuelSide, RulesVariant } from '@/types/cards'

export interface TalewyrdHeroData {
  side: DuelSide
  name: string
  portraitUrl: string | null
  vitality: number
  maxVitality: number
  ember: number
  deckCount: number
  handCount: number
}

export interface TalewyrdFighterData {
  uid: string
  cardId: string
  name: string
  imageUrl: string | null
  rarity: CardRarity
  path: number
  side: DuelSide
  might: number
  mightBonus: number
  endurance: number
  maxEndurance: number
  keywords: string[]
  /** Damage the planned attack die adds. */
  attackDieBonus: number | null
  canAttack: boolean
  blocking: boolean
  isDieTarget: boolean
  /** An ability can be used now; a click opens the ability panel. */
  hasAbility: boolean
}

/** A place on the board the player can choose for the current move. */
export interface BoardTarget {
  side: DuelSide
  path: number
}

export interface TalewyrdBoardSnapshot {
  variant: RulesVariant
  roundNumber: number
  activeSide: DuelSide
  phase: 'main' | 'finished'
  winner: DuelSide | null
  playerHero: TalewyrdHeroData
  opponentHero: TalewyrdHeroData
  playerPaths: (TalewyrdFighterData | null)[]
  opponentPaths: (TalewyrdFighterData | null)[]
  targets: BoardTarget[]
  attackDieHighlight: boolean
}

export interface RolledDieSummary {
  sides: number
  raw_value: number | 'STAR'
  is_star: boolean
}

export function formatShortKeyword(raw: string): string {
  const [name, value] = raw.split(':', 2)
  const word = name.charAt(0).toUpperCase() + name.slice(1).toLowerCase()
  return value ? `${word} ${value}` : word
}
