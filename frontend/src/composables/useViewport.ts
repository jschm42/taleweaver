import type { Ref } from 'vue'
import { useMediaQuery } from '@/composables/useMediaQuery'

/** Phones held upright (Tailwind's `sm` breakpoint); landscape phones are wider and keep the side-by-side layout. */
export const PHONE_QUERY = '(max-width: 639px)'

/** Phone width, or a phone held sideways: small dock buttons in one row. */
export const COMPACT_DOCK_QUERY = '(max-width: 639px), (max-height: 480px)'

/** Where the dock keeps only its most used cards: compact docks and upright tablets. */
export const SHORT_DOCK_QUERY =
  `${COMPACT_DOCK_QUERY}, (max-width: 1023px) and (hover: none), (max-width: 1023px) and (pointer: coarse)`

/** Finger input. Some Samsung phones claim `hover: hover`, so the coarse pointer counts as well. */
export const TOUCH_QUERY = '(hover: none), (pointer: coarse)'

export function usePhoneLayout(): Ref<boolean> {
  return useMediaQuery(PHONE_QUERY)
}

export function useCompactDock(): Ref<boolean> {
  return useMediaQuery(COMPACT_DOCK_QUERY)
}

export function useShortDock(): Ref<boolean> {
  return useMediaQuery(SHORT_DOCK_QUERY)
}

export function useTouchInput(): Ref<boolean> {
  return useMediaQuery(TOUCH_QUERY)
}
