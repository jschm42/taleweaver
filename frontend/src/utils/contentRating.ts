import type { SelectOption } from '@/components/ui/UiSelect.vue'

/** Longest author content guidelines text the server keeps. */
export const CONTENT_GUIDELINES_MAX_LENGTH = 1000

export const AGE_RATING_VALUES = [0, 6, 12, 16, 18] as const

export const AGE_RATING_OPTIONS: SelectOption[] = [
  { value: 0, label: '0+ (All Ages)' },
  { value: 6, label: '6+ (Children)' },
  { value: 12, label: '12+ (Teens)' },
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

/** Note shown with every age rating: the author sets it, no rating body checked it. */
export const AUTHOR_RATING_NOTE = "Author's rating, not an official age rating"

/** Whether an age rating marks a family-friendly adventure (6+ or 12+). */
export function isFamilyRating(rating?: number | null): boolean {
  return rating === 6 || rating === 12
}
