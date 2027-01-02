/** Finger travel (px) that counts as a swipe instead of a tap. */
const SWIPE_DISTANCE_PX = 24

interface SwipeHandlers {
  onUp: () => void
  onDown: () => void
  /** Starts on these elements are left alone (e.g. a popup that scrolls). */
  ignore?: string
}

/**
 * One-finger swipe up or down on an element; taps and sideways moves pass through. The element
 * needs `touch-action: none`, otherwise the browser takes the gesture for scrolling.
 */
export function useVerticalSwipe(handlers: SwipeHandlers) {
  let start: { id: number; x: number; y: number } | null = null

  function onPointerdown(event: PointerEvent): void {
    start = null
    if (event.pointerType === 'mouse' || !event.isPrimary) return
    if (handlers.ignore && (event.target as Element | null)?.closest(handlers.ignore)) return
    start = { id: event.pointerId, x: event.clientX, y: event.clientY }
  }

  function onPointermove(event: PointerEvent): void {
    if (!start || event.pointerId !== start.id) return
    const dx = event.clientX - start.x
    const dy = event.clientY - start.y
    if (Math.abs(dy) < SWIPE_DISTANCE_PX || Math.abs(dy) < Math.abs(dx)) return
    start = null
    if (dy < 0) handlers.onUp()
    else handlers.onDown()
  }

  function stop(): void {
    start = null
  }

  return { pointerdown: onPointerdown, pointermove: onPointermove, pointerup: stop, pointercancel: stop }
}
