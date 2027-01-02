/** restSand — loose grains that run through the lower glass of the hourglass picture. */

const GRAINS = 70
const COLORS = ['#fff3d0', '#f2dca6', '#d9b878']
const MAX_PIXEL_RATIO = 2

/** The same "random" number from 0 to 1 for the same seed, so a grain keeps its path. */
function noise(seed: number): number {
  const value = Math.sin(seed * 127.1 + 11.7) * 43758.5453
  return value - Math.floor(value)
}

/** Grains fall from the top edge to the heap at the bottom edge; `upwards` when time turns back. */
export function paintSand(canvas: HTMLCanvasElement, seconds: number, upwards: boolean): void {
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  const scale = Math.min(window.devicePixelRatio || 1, MAX_PIXEL_RATIO)
  const w = Math.max(1, Math.round(canvas.clientWidth * scale))
  const h = Math.max(1, Math.round(canvas.clientHeight * scale))
  if (canvas.width !== w) canvas.width = w
  if (canvas.height !== h) canvas.height = h
  ctx.clearRect(0, 0, w, h)
  const size = Math.max(scale, w / 34)
  for (let i = 0; i < GRAINS; i += 1) {
    const way = (seconds * (0.9 + noise(i) * 0.5) + noise(i + 90)) % 1
    const fall = upwards ? 1 - way : way
    // Close together at the neck, a little spray above the heap.
    const spread = (noise(i + 40) - 0.5) * (0.08 + fall ** 3 * 0.75)
    ctx.globalAlpha = Math.min(1, (1 - fall) * 5)
    ctx.fillStyle = COLORS[i % COLORS.length]
    ctx.fillRect(w * (0.5 + spread) - size / 2, h * (0.15 * fall + 0.85 * fall ** 2), size, size * (1 + fall))
  }
  ctx.globalAlpha = 1
}
