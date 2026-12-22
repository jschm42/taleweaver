/** Where a card or deck comes from, in words for badges and notices. */
import type { BasedOn, CardCatalogItem } from '@/types/cards'
import type { BadgeTone } from '@/components/ui/UiBadge.vue'

export interface ProvenanceBadge {
  label: string
  tone: BadgeTone
}

/** `Harbor Lantern v1.2 by Jane` */
export function sourceText(source: BasedOn): string {
  const name = source.version ? `${source.name} v${source.version}` : source.name
  return source.author ? `${name} by ${source.author}` : name
}

export function provenanceBadges(item: CardCatalogItem): ProvenanceBadge[] {
  if (item.state === 'core') return [{ label: 'Core card', tone: 'info' }]
  if (item.state === 'original') return [{ label: 'Original', tone: 'info' }]
  const badges: ProvenanceBadge[] = []
  if (item.state === 'modified') badges.push({ label: 'Modified', tone: 'warn' })
  if (item.definition.based_on) {
    badges.push({ label: `Based on ${sourceText(item.definition.based_on)}`, tone: 'neutral' })
  }
  if (item.released_version) badges.push({ label: `Released v${item.released_version}`, tone: 'neutral' })
  return badges
}
