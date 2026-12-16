import type { ActiveStatusEffect } from '@/types'

export interface NormalizedStatusEffect {
  key: string
  id: string
  name: string
  description: string
  category: string
  categoryLabel: string
  isPositive: boolean
  color: string
  icon: string
  stacks: number
  remainingLabel: string | null
  nextTickLabel: string | null
  tickIntervalLabel: string | null
  statModifierChips: string[]
}

const POSITIVE_KEYWORDS = [
  'bless',
  'boost',
  'strength',
  'regen',
  'shield',
  'grace',
  'haste',
  'focus',
  'sharp',
  'vitality',
  'aura',
  'vigor',
  'protect',
  'might',
  'rest',
]

const STATUS_ICONS: [string[], string][] = [
  [['poison', 'venom'], 'ra-poison-cloud'],
  [['bleed', 'wound'], 'ra-bleeding-hearts'],
  [['burn', 'fire'], 'ra-burning-embers'],
  [['freeze', 'frost', 'chill'], 'ra-frost-fire'],
  [['curse'], 'ra-skull'],
  [['blind', 'dark'], 'ra-eyeball'],
  [['stun', 'daze', 'paralyz'], 'ra-lightning-trio'],
  [['fatigue', 'exhaust', 'tired', 'sick', 'hungry'], 'ra-droplet'],
  [['bless', 'holy'], 'ra-sun'],
  [['shield', 'armor', 'protect'], 'ra-shield'],
  [['haste', 'speed', 'quick'], 'ra-player-dodge'],
  [['strength', 'might', 'rage'], 'ra-muscle-up'],
  [['regen', 'heal'], 'ra-health'],
]

const STAT_LABELS: Record<string, string> = {
  strength: 'STR',
  dexterity: 'DEX',
  intelligence: 'INT',
  wisdom: 'WIS',
  charisma: 'CHA',
  armor_class: 'AC',
}

function defaultIcon(name: string, positive: boolean): string {
  const lower = name.toLowerCase()
  const match = STATUS_ICONS.find(([kws]) => kws.some((kw) => lower.includes(kw)))
  if (match) return match[1]
  return positive ? 'ra-aura' : 'ra-heart-burn'
}

export function normalizeStatusEffect(
  raw: string | ActiveStatusEffect | null | undefined,
  index = 0,
): NormalizedStatusEffect | null {
  if (!raw) return null
  if (typeof raw === 'string') {
    const label = raw.trim()
    if (!label) return null
    const positive = POSITIVE_KEYWORDS.some((kw) => label.toLowerCase().includes(kw))
    return {
      key: `${label}-${index}`,
      id: label.toUpperCase().replace(/[^A-Z0-9]+/g, '_'),
      name: label,
      description: '',
      category: positive ? 'buff' : 'ailment',
      categoryLabel: positive ? 'Buff' : 'Ailment',
      isPositive: positive,
      color: positive ? '#38bdf8' : '#f43f5e',
      icon: defaultIcon(label, positive),
      stacks: 1,
      remainingLabel: null,
      nextTickLabel: null,
      tickIntervalLabel: null,
      statModifierChips: [],
    }
  }

  const name = (raw.name || raw.effect_id || raw.id || 'Effect').trim()
  const category = (raw.category || 'debuff').toLowerCase()
  const positive = category === 'buff' || (category === 'ad_hoc' && POSITIVE_KEYWORDS.some((kw) => name.toLowerCase().includes(kw)))
  const rawMods = raw.stat_modifiers || {}
  const statModifierChips = Object.entries(rawMods)
    .filter(([, val]) => typeof val === 'number' && val !== 0)
    .map(([stat, val]) => `${val > 0 ? '+' : ''}${val} ${STAT_LABELS[stat] || stat.toUpperCase()}`)

  return {
    key: `${raw.effect_id || raw.id || name}-${index}`,
    id: raw.effect_id || raw.id || name,
    name,
    description: raw.description || '',
    category,
    categoryLabel: category.replace('_', ' '),
    isPositive: positive,
    color: raw.color || (positive ? '#38bdf8' : '#f43f5e'),
    icon: raw.icon || defaultIcon(name, positive),
    stacks: Math.max(1, Number(raw.stacks || 1)),
    remainingLabel: raw.remaining_label ?? null,
    nextTickLabel: raw.next_tick_label ?? null,
    tickIntervalLabel: raw.tick_interval_label ?? null,
    statModifierChips,
  }
}

export function normalizeStatusList(
  effects: Array<string | ActiveStatusEffect> | null | undefined,
): NormalizedStatusEffect[] {
  if (!Array.isArray(effects)) return []
  return effects
    .map((entry, idx) => normalizeStatusEffect(entry, idx))
    .filter((entry): entry is NormalizedStatusEffect => entry !== null)
}

export function statusBadgeTitle(eff: NormalizedStatusEffect): string {
  const parts = [eff.stacks > 1 ? `${eff.name} (x${eff.stacks})` : eff.name]
  if (eff.remainingLabel) parts.push(`Remaining: ${eff.remainingLabel}`)
  if (eff.tickIntervalLabel) parts.push(`Every ${eff.tickIntervalLabel}`)
  if (eff.statModifierChips.length) parts.push(eff.statModifierChips.join(', '))
  return parts.join(' • ')
}
