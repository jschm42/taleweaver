import type {
  AbilityBlock,
  CardDefinition,
  CardKind,
  CardRarity,
  CardWritePayload,
  DicePrice,
} from '@/types/cards'

/** Editable state of the single-card designer. */
export interface CardFormState {
  id: string
  set_id: string
  name: string
  kind: CardKind
  cost: number
  dice_price: DicePrice | null
  might: number
  endurance: number
  duration: number | null
  keywords: string[]
  abilities: AbilityBlock[]
  flavor: string
  rarity: CardRarity
  author: string
  copyright: string
  license: string
  license_url: string
  version: string
  image_style: string
  image_prompt: string
  origin: string
}

/** Credits a new card starts with (the player's profile defaults). */
export interface CardCreditDefaults {
  author?: string
  copyright?: string
  license?: string
  license_url?: string
}

export function emptyCardForm(credits: CardCreditDefaults = {}): CardFormState {
  return {
    id: '',
    set_id: 'OWN',
    name: '',
    kind: 'FIGHTER',
    cost: 2,
    dice_price: null,
    might: 2,
    endurance: 3,
    duration: null,
    keywords: [],
    abilities: [],
    flavor: '',
    rarity: 'COMMON',
    author: credits.author || '',
    copyright: credits.copyright || '',
    license: credits.license || '',
    license_url: credits.license_url || '',
    version: '1.0',
    image_style: '',
    image_prompt: '',
    origin: 'own',
  }
}

/** The values an AI draft may set; id, set, credits and image style stay the author's. */
export function draftFields(def: CardDefinition): Partial<CardFormState> {
  const isFighter = def.kind === 'FIGHTER'
  return {
    name: def.name,
    kind: def.kind,
    cost: def.cost,
    dice_price: def.dice_price ? { ...def.dice_price } : null,
    might: isFighter ? def.might : 0,
    endurance: isFighter ? Math.max(1, def.endurance) : 0,
    duration: def.kind === 'SEAL' ? (def.duration ?? null) : null,
    keywords: [...def.keywords],
    abilities: def.abilities.map((ab) => ({ ...ab })),
    flavor: def.flavor || '',
    rarity: def.rarity,
    image_prompt: def.image_prompt || '',
  }
}

export function cardToForm(def: CardDefinition): CardFormState {
  return {
    ...emptyCardForm(),
    ...draftFields(def),
    id: def.id,
    set_id: def.set_id || 'OWN',
    author: def.author || '',
    copyright: def.copyright || '',
    license: def.license || '',
    license_url: def.license_url || '',
    version: def.version || '1.0',
    image_style: def.image_style || '',
    origin: def.origin || 'own',
  }
}

function clamp(value: unknown, min: number, max: number): number {
  return Math.max(min, Math.min(max, Math.trunc(Number(value) || 0)))
}

export function formToPayload(form: CardFormState): CardWritePayload {
  const isFighter = form.kind === 'FIGHTER'
  const permanent = form.kind !== 'SEAL' || form.duration == null
  return {
    id: form.id.trim().toUpperCase() || undefined,
    set_id: form.set_id.trim() || 'OWN',
    name: form.name.trim(),
    kind: form.kind,
    cost: clamp(form.cost, 0, 7),
    dice_price: form.dice_price,
    might: isFighter ? clamp(form.might, 0, 20) : 0,
    endurance: isFighter ? clamp(form.endurance, 1, 30) : 0,
    duration: permanent ? null : clamp(form.duration, 1, 10),
    keywords: form.keywords,
    abilities: form.abilities,
    flavor: form.flavor.trim(),
    rarity: form.rarity,
    author: form.author.trim() || null,
    copyright: form.copyright.trim() || null,
    license: form.license.trim() || null,
    license_url: form.license_url.trim() || null,
    version: form.version.trim() || '1.0',
    image_style: form.image_style.trim() || null,
    image_prompt: form.image_prompt.trim() || null,
  }
}
