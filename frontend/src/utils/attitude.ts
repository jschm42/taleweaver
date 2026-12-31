/** An NPC's attitude towards the hero, as the backend sends it on NPC cards (engine/attitudes). */
export interface NpcAttitude {
  value: number
  label: string
}

export const ATTITUDE_LABELS: NpcAttitude[] = [
  { value: -2, label: 'Hostile' },
  { value: -1, label: 'Wary' },
  { value: 0, label: 'Neutral' },
  { value: 1, label: 'Friendly' },
  { value: 2, label: 'Devoted' },
]
