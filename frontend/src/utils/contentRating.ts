import type { SelectOption } from '@/components/ui/UiSelect.vue'

export const AGE_RATING_VALUES = [0, 6, 12, 16, 18] as const

export const AGE_RATING_OPTIONS: SelectOption[] = [
  { value: 0, label: '0+ (All Ages)' },
  { value: 6, label: '6+ (PG)' },
  { value: 12, label: '12+ (PG-13)' },
  { value: 16, label: '16+ (Mature)' },
  { value: 18, label: '18+ (Adults Only)' },
]

export const CONTENT_WARNING_OPTIONS: { id: string; label: string }[] = [
  { id: 'mild_humor', label: 'Mild humor' },
  { id: 'suggestive_themes', label: 'Suggestive themes' },
  { id: 'fantasy_violence', label: 'Fantasy violence' },
  { id: 'mild_horror', label: 'Mild horror' },
  { id: 'horror', label: 'Horror' },
  { id: 'strong_language', label: 'Strong language' },
  { id: 'substance_use', label: 'Substance use' },
  { id: 'graphic_violence', label: 'Graphic violence' },
  { id: 'sexual_content', label: 'Sexual content' },
]

const RATING_LABEL_BY_VALUE = new Map<number, string>(
  AGE_RATING_OPTIONS.map((option) => [Number(option.value), option.label]),
)

const WARNING_LABEL_BY_ID = new Map<string, string>(
  CONTENT_WARNING_OPTIONS.map((option) => [option.id, option.label]),
)

export function formatAgeRating(rating?: number | null): string {
  if (rating === null || rating === undefined) {
    return 'Unrated'
  }
  return `${rating}+`
}

export function formatAgeRatingLong(rating?: number | null): string {
  if (rating === null || rating === undefined) {
    return 'Unrated'
  }
  return RATING_LABEL_BY_VALUE.get(rating) ?? `${rating}+`
}

export function formatContentWarnings(warnings?: string[] | null): string {
  if (!warnings || warnings.length === 0) {
    return ''
  }
  return warnings.map((id) => WARNING_LABEL_BY_ID.get(id) ?? id).join(', ')
}

/** The PG flag of an age rating: `PG` for 6+, `PG-13` for 12+, otherwise null. */
export function pgFlag(rating?: number | null): 'PG' | 'PG-13' | null {
  if (rating === 6) {
    return 'PG'
  }
  if (rating === 12) {
    return 'PG-13'
  }
  return null
}
