/**
 * Zoom and position of the scene map (`MapModal.vue`). The map is drawn around the centre of the
 * viewport: a point `p` of the map, measured from the map's centre, appears at
 * `viewport centre + offset + p * zoom`.
 */
export interface Point {
  x: number
  y: number
}

export interface Size {
  width: number
  height: number
}

export interface MapView {
  zoom: number
  offset: Point
}

/** Free space kept around the outermost scenes. */
const EDGE_SPACE = 24
/** Below this the scene names are too small to read on a phone. */
const MIN_OPENING_ZOOM = 0.6
const MAX_OPENING_ZOOM = 0.9

/** Phones, upright or held sideways. */
export function isCompactMap(viewport: Size): boolean {
  return viewport.width < 640 || viewport.height < 320
}

/**
 * Opening view on phones: the whole map if its names stay readable, otherwise the area around
 * the current scene without showing empty space beyond the map's edge.
 */
export function compactOpeningView(viewport: Size, map: Size, focus: Point): MapView {
  const width = map.width + EDGE_SPACE * 2
  const height = map.height + EDGE_SPACE * 2
  const fit = Math.min(viewport.width / width, viewport.height / height)
  const zoom = Math.min(MAX_OPENING_ZOOM, Math.max(MIN_OPENING_ZOOM, fit))
  const along = (size: number, visible: number, position: number): number => {
    const room = Math.max(0, (size * zoom - visible) / 2)
    return Math.min(room, Math.max(-room, -position * zoom)) || 0
  }
  return {
    zoom,
    offset: { x: along(width, viewport.width, focus.x), y: along(height, viewport.height, focus.y) },
  }
}

/** Offset that keeps the map point under the fingers in place. Fingers are measured from the viewport's centre. */
export function pinchOffset(start: MapView, startFingers: Point, fingers: Point, zoom: number): Point {
  const factor = zoom / start.zoom
  return {
    x: fingers.x - (startFingers.x - start.offset.x) * factor,
    y: fingers.y - (startFingers.y - start.offset.y) * factor,
  }
}
