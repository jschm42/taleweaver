<script setup lang="ts">
/**
 * MapModal — Renders the world map as an interactive, premium HTML/CSS/SVG overlay.
 *
 * Props:
 *   open        — controls modal visibility
 *   mapData     — the raw graph data (nodes + edges)
 *   nodes       — metadata for tooltips (scene details)
 *
 * Emits: close
 */
import { watch, ref, nextTick, onMounted, computed } from 'vue'
import dagre from 'dagre'
import type { WorldMapData } from '@/types'
import { getImageUrl } from '@/utils/game_icons'
import { useDialogSkin } from '@/skins/dialogSkin'
import MapTravelPanel from '@/components/game/MapTravelPanel.vue'
import PlayerRegionMap from '@/components/game/PlayerRegionMap.vue'
import { compactOpeningView, isCompactMap, pinchOffset } from '@/utils/mapView'
import { NO_REGION, filterRegionMap, knownScenesPerRegion } from '@/utils/regionMapView'

const { activeSkin, skinStyle } = useDialogSkin()

const props = defineProps<{
  open: boolean
  mapData: WorldMapData | null
  nodes: Record<string, any>
  isDebug?: boolean
  /** Session id; enables the regions and fast travel strip. */
  gameId?: string
  /** Shown as a page of the game hub: no backdrop, no close button. */
  embedded?: boolean
}>()

const emit = defineEmits<{ (e: 'close'): void; (e: 'travel', sceneId: string, minutes?: number): void }>()

const mapContainer = ref<HTMLDivElement | null>(null)

// World first: with regions the dialog opens on the world map; a region shows its scenes.
const regionView = ref<string | null>(null)
const hasRegions = computed(() => (props.mapData?.sections || []).length > 0)
const showWorld = computed(() => hasRegions.value && !regionView.value)
const regionCounts = computed(() => knownScenesPerRegion(props.mapData))
const viewData = computed<WorldMapData | null>(() =>
  props.mapData && hasRegions.value && regionView.value ? filterRegionMap(props.mapData, regionView.value) : props.mapData,
)
const regionTitle = computed(() =>
  regionView.value === NO_REGION
    ? 'Other places'
    : (props.mapData?.sections || []).find((r) => r.id === regionView.value)?.label || '',
)
const defaultLocalRegionId = computed(() => {
  if (props.mapData?.current_section_id) return props.mapData.current_section_id
  const first = props.mapData?.sections?.[0]?.id
  return first || NO_REGION
})
function openLocalMap(): void {
  regionView.value = defaultLocalRegionId.value
}
watch(() => props.open, (isOpen) => {
  if (isOpen) regionView.value = null
})

// Tooltip State
const hoveredNodeId = ref<string | null>(null)
const hoveredNode = ref<any | null>(null)
const tooltipPos = ref({ x: 0, y: 0 })

// Exit Tooltip State
const hoveredExit = ref<{
  label: string
  from: string
  to: string
  isLocked: boolean
  closed?: string
  isDynamic?: boolean
  dynamicZone?: Record<string, any> | null
} | null>(null)
const hoveredExitPos = ref({ x: 0, y: 0 })

// Zoom & Pan State
const zoom = ref(1)
const offset = ref({ x: 0, y: 0 })
const isPanning = ref(false)
const lastMousePos = ref({ x: 0, y: 0 })
const lastFocusedSceneId = ref<string | null>(null)

const margin = 100
const EXIT_CIRCLE_EDGE_OFFSET = 30

const mysteriousSayings = [
  "The shadows here seem to whisper secrets...",
  "A path into the unknown. Dare you enter?",
  "Something waits in the darkness.",
  "The air grows cold as you look this way.",
  "A mystery yet to be solved.",
  "Beyond this point, the map is blank.",
  "Curiosity killed the cat, but satisfaction brought it back.",
  "What lies ahead? Only one way to find out.",
  "The fog of war hides many things.",
  "A place where legends are born... or forgotten."
]

const mysteriousSaying = computed(() => {
  if (!hoveredNode.value?.isUnknown && hoveredNode.value?.label !== '?') return ''
  const id = hoveredNode.value?.id || 'unknown'
  let hash = 0
  for (let i = 0; i < id.length; i++) {
    hash = ((hash << 5) - hash) + id.charCodeAt(i)
    hash |= 0
  }
  const index = Math.abs(hash) % mysteriousSayings.length
  return mysteriousSayings[index]
})

function resetView() {
  zoom.value = 1
  offset.value = { x: 0, y: 0 }
  if (viewData.value?.current_scene_id) {
    // Center on current node so the player sees where they are right now
    nextTick(() => {
      focusOnCurrentNode()
      lastFocusedSceneId.value = viewData.value?.current_scene_id || null
    })
  }
}

function focusOnCurrentNode() {
  if (!layoutData.value || !mapContainer.value) return
  const currentId = viewData.value?.current_scene_id
  const node = currentId
    ? layoutData.value.nodes.find(n => n.id === safeId(currentId))
    : layoutData.value.nodes[0]
  if (!node) return

  const containerRect = mapContainer.value.getBoundingClientRect()
  const nodeCenterX = node.x + margin
  const nodeCenterY = node.y + margin

  if (isCompactMap(containerRect)) {
    const { width, height } = layoutData.value
    const view = compactOpeningView(containerRect, layoutData.value, { x: node.x - width / 2, y: node.y - height / 2 })
    zoom.value = view.zoom
    offset.value = view.offset
    return
  }

  const targetZoom = Math.max(1, zoom.value)

  const containerWidth = layoutData.value.width + margin * 2
  const containerHeight = layoutData.value.height + margin * 2

  // Center the node in the viewport
  offset.value = {
    x: (containerWidth / 2 - nodeCenterX) * targetZoom,
    y: (containerHeight / 2 - nodeCenterY) * targetZoom
  }
  zoom.value = targetZoom
}

function safeId(raw: string): string {
  if (!raw) return ''
  return raw.replace(/-/g, '_')
            .split('')
            .map(c => /[\p{L}\p{N}_]/u.test(c) ? c : '_')
            .join('')
            .toUpperCase()
}

// Reactive layout structure
const layoutData = ref<{
  nodes: Array<{
    id: string
    label: string
    x: number
    y: number
    width: number
    height: number
    isCurrent: boolean
    isVisited: boolean
    isUnknown: boolean
    isDynamic: boolean
    dynamicZone: Record<string, any> | null
    imageUrl: string | null
    description: string
  }>
  edges: Array<{
    from: string
    to: string
    points: Array<{ x: number, y: number }>
    label: string
    isLocked: boolean
    closed: string
    exitType: string
    isBidirectional: boolean
    isDynamic: boolean
    dynamicZone: Record<string, any> | null
  }>
  width: number
  height: number
} | null>(null)

function updateLayout() {
  if (!viewData.value) {
    layoutData.value = null
    return
  }

  const g = new dagre.graphlib.Graph()
  g.setGraph({ rankdir: 'LR', nodesep: 64, edgesep: 40, ranksep: 110 })
  g.setDefaultEdgeLabel(() => ({}))

  const visitedIdsList = Object.keys(viewData.value.nodes).sort()
  const visitedIds = new Set(visitedIdsList)
  const currentId = viewData.value.current_scene_id
  if (currentId) visitedIds.add(currentId)

  // 1. Set Nodes in graph
  visitedIds.forEach(id => {
    // 160x120 premium card size
    g.setNode(id, { width: 160, height: 120 })
  })

  // 2. Set Edges
  viewData.value.edges.forEach(edge => {
    const fromId = safeId(edge.from)
    const toId = safeId(edge.to)
    if (!g.hasNode(fromId) || !g.hasNode(toId)) return
    g.setEdge(fromId, toId, {
      label: edge.label || '',
      isLocked: edge.is_locked || false,
      exitType: edge.exit_type || 'one_way'
    })
  })

  dagre.layout(g)

  const graphInfo = g.graph()

  const nodes = g.nodes().map(id => {
    const node = g.node(id)
    const sessionNode = viewData.value!.nodes[id]
    const isUnknown = !!sessionNode?.is_unknown
    const isCurrent = id === currentId
    // Revealed scenes (a revealed exit leads there) are known, but not visited yet.
    const isRevealed = !!sessionNode?.is_revealed
    const isVisited = !!sessionNode && !isUnknown && !isRevealed
    const dbNode = props.nodes[id] || {}
    const isDynamic = !!sessionNode?.is_dynamic || id.startsWith('DYN_')
    const dynamicZone = (sessionNode?.dynamic_zone && typeof sessionNode.dynamic_zone === 'object')
      ? sessionNode.dynamic_zone
      : null

    return {
      id,
      label: isUnknown ? '?' : (sessionNode?.label || dbNode.label || id),
      x: node.x,
      y: node.y,
      width: node.width,
      height: node.height,
      isCurrent,
      isVisited,
      isUnknown,
      isDynamic,
      dynamicZone,
      imageUrl: isUnknown ? null : (sessionNode?.image_url || dbNode.image_url || null),
      description: isUnknown ? '' : (sessionNode?.description || dbNode.description || '')
    }
  })

  const edges = g.edges().map(e => {
    const edge = g.edge(e)
    const rawEdge = viewData.value!.edges.find(re => 
      (safeId(re.from) === e.v && safeId(re.to) === e.w) ||
      (safeId(re.from) === e.w && safeId(re.to) === e.v)
    )
    const exitType = String(edge.exitType || rawEdge?.exit_type || 'one_way')
    const dynamicZone = (rawEdge?.dynamic_zone && typeof rawEdge.dynamic_zone === 'object')
      ? (rawEdge.dynamic_zone as Record<string, any>)
      : null
    return {
      from: e.v,
      to: e.w,
      points: edge.points || [],
      label: edge.label || rawEdge?.label || '',
      isLocked: edge.isLocked || rawEdge?.is_locked || false,
      closed: String(rawEdge?.closed || ''),
      exitType,
      isBidirectional: exitType === 'bidirectional',
      isDynamic: !!dynamicZone,
      dynamicZone,
    }
  })

  layoutData.value = {
    nodes,
    edges,
    width: graphInfo.width || 800,
    height: graphInfo.height || 600
  }
}

// Image of the scene the player is in, used as the map's blurred backdrop.
const currentSceneImage = computed(() => {
  const currentId = viewData.value?.current_scene_id
  if (!currentId) return null
  const raw = viewData.value?.nodes?.[currentId]?.image_url || props.nodes[currentId]?.image_url
  return raw ? getImageUrl(raw) : null
})

// Compute exit circles positions at the ends of paths
const exitCircles = computed(() => {
  if (!layoutData.value) return []
  const circles: Array<{
    id: string
    x: number
    y: number
    from: string
    to: string
    label: string
    isLocked: boolean
    closed: string
    exitType: string
    isDynamic: boolean
    dynamicZone: Record<string, any> | null
  }> = []

  layoutData.value.edges.forEach((edge, edgeIdx) => {
    const points = edge.points
    if (!points || points.length < 2) return

    // Circle at the end of the edge (pointing to 'to' scene)
    const endPoint = points[points.length - 1]
    const beforeEndPoint = points[points.length - 2]
    const endCirclePoint = movePointToward(endPoint, beforeEndPoint, EXIT_CIRCLE_EDGE_OFFSET)
    const fromNode = layoutData.value!.nodes.find(n => n.id === edge.from)
    const toNode = layoutData.value!.nodes.find(n => n.id === edge.to)
    circles.push({
      id: `exit-end-${edgeIdx}`,
      x: endCirclePoint.x + margin,
      y: endCirclePoint.y + margin,
      from: fromNode?.label || edge.from,
      to: toNode?.label || edge.to,
      label: edge.label || `Exit to ${toNode?.label || edge.to}`,
      isLocked: edge.isLocked,
      closed: edge.closed,
      exitType: edge.exitType,
      isDynamic: edge.isDynamic,
      dynamicZone: edge.dynamicZone,
    })

    // If bidirectional, also add a circle at the start of the edge (pointing back to 'from' scene)
    if (edge.isBidirectional) {
      const startPoint = points[0]
      const afterStartPoint = points[1]
      const startCirclePoint = movePointToward(startPoint, afterStartPoint, EXIT_CIRCLE_EDGE_OFFSET)
      circles.push({
        id: `exit-start-${edgeIdx}`,
        x: startCirclePoint.x + margin,
        y: startCirclePoint.y + margin,
        from: toNode?.label || edge.to,
        to: fromNode?.label || edge.from,
        label: edge.label || `Exit to ${fromNode?.label || edge.from}`,
        isLocked: edge.isLocked,
        closed: edge.closed,
        exitType: edge.exitType,
        isDynamic: edge.isDynamic,
        dynamicZone: edge.dynamicZone,
      })
    }
  })

  return circles
})

function movePointToward(
  anchor: { x: number; y: number },
  toward: { x: number; y: number } | undefined,
  distance: number
) {
  if (!toward || distance <= 0) return anchor
  const dx = toward.x - anchor.x
  const dy = toward.y - anchor.y
  const length = Math.hypot(dx, dy)
  if (!Number.isFinite(length) || length <= 0.0001) return anchor
  const step = Math.min(distance, length - 0.5)
  if (step <= 0) return anchor
  return {
    x: anchor.x + (dx / length) * step,
    y: anchor.y + (dy / length) * step
  }
}

function getEdgePath(points: Array<{ x: number, y: number }>) {
  if (!points || points.length === 0) return ''
  return `M ${points[0].x + margin} ${points[0].y + margin} ` +
         points.slice(1).map(p => `L ${p.x + margin} ${p.y + margin}`).join(' ')
}

// Mouse / touch controls for viewport panning and zooming
const activePointers = new Map<number, { x: number; y: number }>()
let pinchStartDistance = 0
let pinchStartZoom = 1
let pinchStartOffset = { x: 0, y: 0 }
let pinchCenter = { x: 0, y: 0 }

function getPointerPos(e: PointerEvent | MouseEvent) {
  return { x: e.clientX, y: e.clientY }
}

function handlePointerDown(e: PointerEvent) {
  if (!mapContainer.value) return
  // Capture pointer so we keep receiving move/up events even if finger leaves the element
  try {
    (e.target as Element).setPointerCapture?.(e.pointerId)
  } catch {
    // ignore — older browsers without setPointerCapture
  }
  activePointers.set(e.pointerId, getPointerPos(e))

  if (activePointers.size === 1) {
    // Single pointer → start panning
    isPanning.value = true
    lastMousePos.value = getPointerPos(e)
  } else if (activePointers.size === 2) {
    // Two pointers → start pinch zoom
    isPanning.value = false
    const [p1, p2] = Array.from(activePointers.values())
    pinchStartDistance = Math.hypot(p2.x - p1.x, p2.y - p1.y)
    pinchStartZoom = zoom.value
    pinchStartOffset = { ...offset.value }
    pinchCenter = { x: (p1.x + p2.x) / 2, y: (p1.y + p2.y) / 2 }
  }
}

function handlePointerMove(e: PointerEvent) {
  if (!activePointers.has(e.pointerId)) return
  activePointers.set(e.pointerId, getPointerPos(e))

  if (activePointers.size === 1 && isPanning.value) {
    // Pan
    const pos = getPointerPos(e)
    offset.value.x += pos.x - lastMousePos.value.x
    offset.value.y += pos.y - lastMousePos.value.y
    lastMousePos.value = pos
  } else if (activePointers.size === 2) {
    // Pinch zoom — keep the midpoint between the two fingers stationary in screen space
    const [p1, p2] = Array.from(activePointers.values())
    const distance = Math.hypot(p2.x - p1.x, p2.y - p1.y)
    if (pinchStartDistance <= 0) return

    const rect = mapContainer.value?.getBoundingClientRect()
    if (!rect) return

    const newCenter = { x: (p1.x + p2.x) / 2, y: (p1.y + p2.y) / 2 }
    const factor = distance / pinchStartDistance
    const newZoom = Math.max(0.2, Math.min(3, pinchStartZoom * factor))
    zoom.value = newZoom

    const fromCenter = (point: { x: number; y: number }) => ({
      x: point.x - rect.left - rect.width / 2,
      y: point.y - rect.top - rect.height / 2
    })
    offset.value = pinchOffset(
      { zoom: pinchStartZoom, offset: pinchStartOffset },
      fromCenter(pinchCenter),
      fromCenter(newCenter),
      newZoom
    )
  }
}

function handlePointerUp(e: PointerEvent) {
  activePointers.delete(e.pointerId)
  try {
    (e.target as Element).releasePointerCapture?.(e.pointerId)
  } catch {
    // ignore
  }
  if (activePointers.size < 2) {
    pinchStartDistance = 0
  }
  if (activePointers.size === 0) {
    isPanning.value = false
  } else if (activePointers.size === 1) {
    // Drop back to pan mode using the remaining pointer
    const [pos] = Array.from(activePointers.values())
    lastMousePos.value = pos
    isPanning.value = true
  }
}

function handlePointerCancel(e: PointerEvent) {
  handlePointerUp(e)
}

function handleWheel(e: WheelEvent) {
  e.preventDefault()
  const delta = e.deltaY > 0 ? 0.9 : 1.1
  zoom.value = Math.max(0.2, Math.min(3, zoom.value * delta))
}

// Handlers for node tooltips
function handleNodeMouseEnter(node: any, event: MouseEvent) {
  hoveredNodeId.value = node.id
  hoveredNode.value = node
  tooltipPos.value = { x: event.clientX, y: event.clientY }
}

function handleNodeMouseLeave() {
  hoveredNodeId.value = null
  hoveredNode.value = null
}

function handleNodeMouseMove(event: MouseEvent) {
  tooltipPos.value = { x: event.clientX, y: event.clientY }
}

// Handlers for exit tooltips
function handleExitMouseEnter(exit: any, event: MouseEvent) {
  hoveredExit.value = {
    label: exit.label,
    from: exit.from,
    to: exit.to,
    isLocked: exit.isLocked,
    closed: exit.closed || '',
    isDynamic: !!exit.isDynamic,
    dynamicZone: exit.dynamicZone || null,
  }
  hoveredExitPos.value = { x: event.clientX, y: event.clientY }
}

function handleExitMouseLeave() {
  hoveredExit.value = null
}

function handleExitMouseMove(event: MouseEvent) {
  hoveredExitPos.value = { x: event.clientX, y: event.clientY }
}

watch(() => props.open, (isOpen) => {
  if (isOpen) {
    updateLayout()
    nextTick(() => {
      focusOnCurrentNode()
      lastFocusedSceneId.value = viewData.value?.current_scene_id || null
    })
  } else {
    lastFocusedSceneId.value = null
  }
})

// World map, local map and single regions have their own layouts: each opens on the current scene.
watch(regionView, () => {
  if (!props.open) return
  nextTick(() => {
    updateLayout()
    focusOnCurrentNode()
  })
})

watch(() => viewData.value, (newMapData) => {
  if (props.open) {
    updateLayout()
    if (newMapData && newMapData.current_scene_id !== lastFocusedSceneId.value) {
      nextTick(() => {
        focusOnCurrentNode()
        lastFocusedSceneId.value = newMapData.current_scene_id || null
      })
    }
  }
}, { deep: true })

onMounted(() => {
  if (props.open) {
    updateLayout()
    nextTick(() => {
      focusOnCurrentNode()
      lastFocusedSceneId.value = viewData.value?.current_scene_id || null
    })
  }
})
</script>

<template>
  <!-- Backdrop -->
  <Teleport to="body" :disabled="embedded">
    <Transition name="fade">
      <div
        v-if="open"
        class="tw-skin fixed inset-0 z-50 flex items-center justify-center p-4"
        :class="{ 'tw-embedded': embedded }"
        :data-skin="activeSkin"
        :style="skinStyle"
      >
        <!-- Overlay -->
        <div
          v-if="!embedded"
          class="tw-dialog-backdrop absolute inset-0"
          @click="emit('close')"
        />

        <!-- Modal panel -->
        <div class="tw-dialog relative z-10 w-full max-w-5xl h-[90vh] sm:h-[80vh] flex flex-col overflow-hidden animate-modal-in" role="dialog" aria-modal="true" aria-label="World Map">
          <!-- Header -->
          <div class="tw-dialog-header flex max-sm:flex-wrap items-center justify-between gap-x-4 gap-y-1.5 px-4 sm:px-8 py-3 max-sm:!px-2 max-sm:py-1.5 sm:py-5 [@media(max-height:480px)]:!py-1 shrink-0">
            <!-- On phones the hub's bar already says "Map": only a region's name is shown. -->
            <div class="flex items-center gap-2 sm:gap-3 shrink-0 [@media(max-height:480px)]:!hidden" :class="{ 'max-sm:hidden': embedded && !regionView, 'max-sm:w-full max-sm:px-2': regionView }">
              <i class="ra ra-map tw-dialog-eyebrow text-xl sm:text-2xl shrink-0"></i>
              <div class="min-w-0">
                <h2 class="tw-dialog-title text-base sm:text-2xl">{{ regionView ? regionTitle || 'World Map' : 'World Map' }}</h2>
                <p class="tw-muted hidden sm:block text-xs mt-0.5">Tactical Sketch of your journey</p>
              </div>
            </div>
            <div class="flex flex-wrap items-center justify-end gap-2 sm:gap-x-4 min-w-0 max-sm:w-full max-sm:justify-between">
              <!-- Legend -->
              <div class="tw-muted hidden sm:flex items-center gap-4 text-xxs [@media(max-height:480px)]:!hidden">
                <span class="flex items-center gap-1.5">
                  <span class="inline-block w-3 h-3 rounded-md bg-emerald-950 border border-emerald-500 shadow-sm shadow-emerald-500/50"></span> Current Location
                </span>
                <span class="flex items-center gap-1.5">
                  <span class="inline-block w-3 h-3 rounded-md bg-slate-900 border border-slate-700"></span> Visited
                </span>
                <span class="flex items-center gap-1.5">
                  <!-- One-way arrow symbol -->
                  <svg width="22" height="10" viewBox="0 0 22 10" class="inline-block">
                    <line x1="1" y1="5" x2="16" y2="5" stroke="#f97316" stroke-width="2"/>
                    <polygon points="14,1 21,5 14,9" fill="#f97316"/>
                  </svg>
                  One-way
                </span>
                <span class="flex items-center gap-1.5">
                  <!-- Bidirectional line symbol -->
                  <svg width="22" height="10" viewBox="0 0 22 10" class="inline-block">
                    <circle cx="2" cy="5" r="2.5" fill="#ffd97d"/>
                    <line x1="4" y1="5" x2="18" y2="5" stroke="#ffd97d" stroke-width="2"/>
                    <circle cx="20" cy="5" r="2.5" fill="#ffd97d"/>
                  </svg>
                  Two-way
                </span>
                <span class="flex items-center gap-1.5">
                  <span class="inline-block w-3 h-3 rounded-md bg-violet-950/80 border border-dashed border-violet-400"></span> Dynamic Zone
                </span>
              </div>

              <div
                v-if="hasRegions"
                role="tablist"
                aria-label="Map view"
                class="tw-dialog-chip !opacity-100 flex items-center !rounded-full !p-1 gap-1 text-sm border border-white/20 bg-black/40"
              >
                <button
                  type="button"
                  role="tab"
                  :aria-selected="showWorld"
                  class="px-3.5 max-sm:px-2 py-1.5 max-sm:min-h-10 max-sm:text-xs rounded-full transition-colors flex items-center gap-1.5 cursor-pointer font-medium whitespace-nowrap"
                  :class="showWorld ? 'bg-amber-500/25 text-amber-100 border border-amber-400/50 shadow-sm' : 'text-slate-300 hover:text-white hover:bg-white/10 border border-transparent'"
                  @click="regionView = null"
                >
                  <i class="ra ra-map text-base" aria-hidden="true"></i>
                  <span>World<span class="max-sm:sr-only"> map</span></span>
                </button>
                <button
                  type="button"
                  role="tab"
                  :aria-selected="!showWorld"
                  class="px-3.5 max-sm:px-2 py-1.5 max-sm:min-h-10 max-sm:text-xs rounded-full transition-colors flex items-center gap-1.5 cursor-pointer font-medium whitespace-nowrap"
                  :class="!showWorld ? 'bg-amber-500/25 text-amber-100 border border-amber-400/50 shadow-sm' : 'text-slate-300 hover:text-white hover:bg-white/10 border border-transparent'"
                  @click="openLocalMap"
                >
                  <i class="ra ra-compass text-base" aria-hidden="true"></i>
                  <span>Local<span class="max-sm:sr-only"> map</span></span>
                </button>
              </div>

              <!-- Map Controls -->
              <div v-if="!showWorld" class="tw-dialog-chip !opacity-100 flex items-center !rounded-full !px-1.5 !py-1 gap-0.5 sm:gap-1">
                <button
                  @click="zoom = Math.max(0.2, zoom - 0.1)"
                  class="tw-map-tool p-1.5 max-sm:p-2.5 rounded-full transition-colors"
                  title="Zoom Out"
                >
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M20 12H4" />
                  </svg>
                </button>
                <span :class="{ 'max-sm:hidden': hasRegions }" class="text-xxs font-mono min-w-[2.5rem] sm:min-w-[3rem] text-center">{{ Math.round(zoom * 100) }}%</span>
                <button
                  @click="zoom = Math.min(3, zoom + 0.1)"
                  class="tw-map-tool p-1.5 max-sm:p-2.5 rounded-full transition-colors"
                  title="Zoom In"
                >
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
                  </svg>
                </button>
                <div class="w-px h-4 bg-current opacity-30 mx-0.5 sm:mx-1"></div>
                <button
                  @click="resetView"
                  class="tw-map-tool p-1.5 max-sm:p-2.5 rounded-full transition-colors"
                  title="Reset View"
                >
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                  </svg>
                </button>
              </div>

              <button
                v-if="!embedded"
                type="button"
                @click="emit('close')"
                class="tw-dialog-icon-button p-1.5 sm:p-2"
                title="Close"
                aria-label="Close"
              >
                <svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
          </div>

          <!-- Map Container -->
          <div class="flex-grow overflow-auto p-2 sm:p-6 relative bg-radial-gradient" ref="mapContainer">
            <!-- Empty state -->
            <div
              v-if="!mapData"
              class="absolute inset-0 flex flex-col items-center justify-center text-slate-600"
            >
              <i class="ra ra-compass text-6xl mb-4 opacity-50"></i>
              <p class="text-lg font-medium">No map data yet</p>
              <p class="text-sm mt-1">Start your adventure to reveal the world.</p>
            </div>

            <!-- World map: the regions; a click opens the region's scenes -->
            <div v-else-if="showWorld" class="w-full h-full flex flex-col gap-3 relative z-10">
              <PlayerRegionMap
                class="flex-grow"
                :regions="mapData.sections || []"
                :links="mapData.section_links || []"
                :current-region-id="mapData.current_section_id || null"
                :layout="mapData.world_map_layout || null"
                @open="(id) => (regionView = id)"
              />
              <button
                v-if="regionCounts[NO_REGION]"
                type="button"
                class="tw-dialog-chip !opacity-100 self-start text-xs"
                @click="regionView = NO_REGION"
              >
                Other places ({{ regionCounts[NO_REGION] }})
              </button>
            </div>

            <!-- Redesigned view layer -->
            <div
              v-else
              class="w-full h-full flex items-center justify-center relative z-10 select-none overflow-hidden touch-none"
              @wheel="handleWheel"
              @pointerdown="handlePointerDown"
              @pointermove="handlePointerMove"
              @pointerup="handlePointerUp"
              @pointercancel="handlePointerCancel"
              @pointerleave="handlePointerUp"
            >
              <!-- Viewport container that gets translated/zoomed -->
              <div 
                class="relative shrink-0 origin-center will-change-transform cursor-grab active:cursor-grabbing"
                :style="{ 
                  width: (layoutData?.width || 800) + margin * 2 + 'px',
                  height: (layoutData?.height || 600) + margin * 2 + 'px',
                  transform: `translate(${offset.x}px, ${offset.y}px) scale(${zoom})`,
                  transformOrigin: 'center center'
                }"
              >
                <!-- SVG overlay for connections/edges -->
                <svg 
                  class="absolute inset-0 pointer-events-none z-0"
                  :width="(layoutData?.width || 800) + margin * 2"
                  :height="(layoutData?.height || 600) + margin * 2"
                >
                  <defs>
                    <!-- One-way arrowhead: bold single tip -->
                    <marker
                      id="arrow-oneway"
                      viewBox="0 0 12 12"
                      refX="10"
                      refY="6"
                      markerWidth="7"
                      markerHeight="7"
                      orient="auto-start-reverse"
                    >
                      <path d="M 0 1 L 11 6 L 0 11 Z" fill="#f97316" />
                    </marker>

                    <!-- Bidirectional: small dot at both ends -->
                    <marker
                      id="dot-bidir"
                      viewBox="0 0 10 10"
                      refX="5"
                      refY="5"
                      markerWidth="5"
                      markerHeight="5"
                      orient="auto"
                    >
                      <circle cx="5" cy="5" r="3.5" fill="#ffd97d" />
                    </marker>

                    <!-- Dynamic zone arrowhead and dot -->
                    <marker
                      id="arrow-dynamic"
                      viewBox="0 0 12 12"
                      refX="10"
                      refY="6"
                      markerWidth="7"
                      markerHeight="7"
                      orient="auto-start-reverse"
                    >
                      <path d="M 0 1 L 11 6 L 0 11 Z" fill="#c084fc" />
                    </marker>

                    <marker
                      id="dot-dynamic"
                      viewBox="0 0 10 10"
                      refX="5"
                      refY="5"
                      markerWidth="5"
                      markerHeight="5"
                      orient="auto"
                    >
                      <circle cx="5" cy="5" r="3.5" fill="#c084fc" />
                    </marker>
                  </defs>

                  <!-- Draw SVG edge paths -->
                  <g v-if="layoutData">
                    <path
                      v-for="(edge, idx) in layoutData.edges"
                      :key="idx"
                      :d="getEdgePath(edge.points)"
                      :stroke="edge.isDynamic ? '#c084fc' : (edge.isBidirectional ? '#ffd97d' : '#f97316')"
                      :stroke-width="edge.isLocked ? 2 : 2.5"
                      :stroke-dasharray="edge.isLocked || edge.closed ? '6,5' : (edge.isDynamic ? '4,3' : 'none')"
                      fill="none"
                      class="transition-opacity duration-300"
                      :class="{ 'opacity-50': edge.isLocked || edge.closed }"
                      :marker-end="edge.isDynamic ? (edge.isBidirectional ? 'url(#dot-dynamic)' : 'url(#arrow-dynamic)') : (edge.isBidirectional ? 'url(#dot-bidir)' : 'url(#arrow-oneway)')"
                      :marker-start="edge.isBidirectional ? (edge.isDynamic ? 'url(#dot-dynamic)' : 'url(#dot-bidir)') : 'none'"
                    />
                  </g>
                </svg>

                <!-- Node HTML Cards -->
                <div v-if="layoutData" class="absolute inset-0 pointer-events-none z-10">
                  <div
                    v-for="node in layoutData.nodes"
                    :key="node.id"
                    class="absolute pointer-events-auto cursor-pointer group"
                    :style="{
                      left: (node.x - node.width / 2 + margin) + 'px',
                      top: (node.y - node.height / 2 + margin) + 'px',
                      width: node.width + 'px',
                      height: node.height + 'px'
                    }"
                    @mouseenter="handleNodeMouseEnter(node, $event)"
                    @mouseleave="handleNodeMouseLeave"
                    @mousemove="handleNodeMouseMove($event)"
                  >
                    <!-- Modern card showing scene thumbnail -->
                    <div 
                      class="w-full h-full rounded-2xl border bg-slate-900 overflow-hidden flex flex-col transition-all duration-300 shadow-lg group-hover:scale-105 group-hover:shadow-2xl"
                      :class="[
                        node.isCurrent 
                          ? 'border-emerald-500 shadow-emerald-950/50 shadow-md ring-2 ring-emerald-500/30' 
                          : node.isUnknown && node.isDynamic
                            ? 'border-violet-500/60 bg-violet-950/30 border-dashed'
                            : node.isUnknown 
                              ? 'border-slate-800 bg-slate-950/80 border-dashed' 
                              : node.isDynamic
                                ? 'border-violet-500/40 hover:border-violet-400'
                                : 'border-slate-700 hover:border-amber-500/50'
                      ]"
                    >
                      <!-- Thumbnail area -->
                      <div class="flex-grow relative bg-slate-950 overflow-hidden">
                        <div v-if="node.isUnknown" class="w-full h-full flex flex-col items-center justify-center" :class="node.isDynamic ? 'bg-violet-950/40' : 'bg-black/60'">
                          <span
                            class="text-4xl font-extrabold group-hover:scale-110 transition-all duration-300"
                            :class="node.isDynamic ? 'text-violet-300' : 'text-slate-750 group-hover:text-slate-650'"
                          >{{ node.isDynamic ? '✦ ?' : '?' }}</span>
                          <span
                            v-if="node.isDynamic"
                            class="mt-1 px-1.5 py-0.5 rounded text-[8px] font-black uppercase tracking-wider bg-violet-500/20 text-violet-300 border border-violet-500/40"
                          >Dynamic</span>
                        </div>
                        <template v-else>
                          <img 
                            v-if="node.imageUrl" 
                            :src="getImageUrl(node.imageUrl)" 
                            class="w-full h-full object-cover transition-transform duration-505 group-hover:scale-110" 
                          />
                          <div 
                            v-else 
                            class="w-full h-full flex items-center justify-center bg-slate-850 text-slate-600"
                          >
                            <i class="ra ra-compass text-3xl opacity-40"></i>
                          </div>
                          <div class="absolute inset-0 bg-gradient-to-t from-slate-900/90 via-slate-900/20 to-transparent"></div>
                          
                          <!-- Map Pin Badge for Current Location -->
                          <span 
                            v-if="node.isCurrent" 
                            class="absolute top-2 right-2 bg-emerald-500 text-black text-[9px] max-sm:text-[13px] font-black uppercase px-2 py-0.5 rounded-full flex items-center gap-1 shadow-md animate-pulse z-20"
                          >
                            <span class="w-1.5 h-1.5 rounded-full bg-black animate-ping"></span> Here
                          </span>
                          <span
                            v-if="node.isDynamic"
                            class="absolute top-2 left-2 bg-violet-500/25 text-violet-200 border border-violet-400/40 text-[8px] font-black uppercase px-1.5 py-0.5 rounded-full backdrop-blur-sm z-20"
                          >Dynamic</span>
                        </template>
                      </div>

                      <!-- Text label bar -->
                      <div 
                        class="h-10 max-sm:h-12 px-3 max-sm:px-2 flex items-center justify-between shrink-0 bg-slate-900/95 border-t border-slate-800"
                        :class="{ 'bg-emerald-950/30 border-emerald-900/40': node.isCurrent }"
                      >
                        <span 
                          class="text-[11px] font-bold truncate tracking-wide max-sm:text-[17px] max-sm:leading-[1.15] max-sm:tracking-normal max-sm:line-clamp-2 max-sm:whitespace-normal"
                          :class="[
                            node.isCurrent 
                              ? 'text-emerald-400' 
                              : node.isUnknown && node.isDynamic
                                ? 'text-violet-300 italic'
                                : node.isUnknown 
                                  ? 'text-slate-500 italic' 
                                  : 'text-slate-200'
                          ]"
                        >
                          {{ node.isUnknown && node.isDynamic ? (node.dynamicZone?.zone_id || 'Dynamic Zone') : node.label }}
                        </span>
                        <span v-if="node.isUnknown && node.isDynamic" class="text-[8px] text-violet-300 uppercase font-bold">Dynamic</span>
                        <span v-else-if="node.isVisited && !node.isCurrent" class="max-sm:hidden text-[9px] text-slate-500 uppercase font-bold">Visited</span>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- Exit Interactive Circles at ends of paths -->
                <div v-if="layoutData" class="absolute inset-0 pointer-events-none z-20">
                  <div 
                    v-for="exit in exitCircles"
                    :key="exit.id"
                    class="absolute pointer-events-auto"
                    :style="{
                      left: (exit.x - 12) + 'px',
                      top: (exit.y - 12) + 'px',
                      width: '24px',
                      height: '24px'
                    }"
                    @mouseenter="handleExitMouseEnter(exit, $event)"
                    @mouseleave="handleExitMouseLeave"
                    @mousemove="handleExitMouseMove($event)"
                  >
                    <button 
                      class="w-full h-full rounded-full border flex items-center justify-center transition-all duration-300 shadow-md transform hover:scale-125"
                      :class="[
                        exit.isLocked
                          ? 'bg-amber-950 border-amber-500 text-amber-400 hover:bg-amber-900'
                          : exit.isDynamic
                            ? 'bg-violet-950 border-violet-400 text-violet-300 hover:bg-violet-900'
                            : 'bg-slate-900 border-slate-700 text-slate-400 hover:border-emerald-500 hover:text-emerald-400'
                      ]"
                    >
                      <svg v-if="exit.isLocked" xmlns="http://www.w3.org/2000/svg" class="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                      </svg>
                      <span v-else-if="exit.isDynamic" class="text-[7px] font-black uppercase font-mono">dyn</span>
                      <span v-else class="text-[7px] font-black uppercase font-mono">exit</span>
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <!-- Current scene backdrop (blurred and darkened) -->
            <div v-if="currentSceneImage" class="absolute inset-0 overflow-hidden pointer-events-none z-0" aria-hidden="true">
              <div
                class="map-scene-backdrop absolute inset-0"
                :style="{ backgroundImage: `url(${currentSceneImage})` }"
              ></div>
              <div class="absolute inset-0 bg-slate-950/40"></div>
            </div>

            <!-- Gradient Glow -->
            <div class="absolute inset-0 bg-gradient-to-tr from-emerald-500/5 via-transparent to-amber-500/5 pointer-events-none z-0"></div>

            <!-- HOVER TOOLTIP -->
            <Teleport to="body">
              <Transition name="tooltip">
                <div 
                  v-if="hoveredNode" 
                  class="fixed z-[100] pointer-events-none transition-all duration-75"
                  :style="{ left: (tooltipPos.x + 20) + 'px', top: (tooltipPos.y - 40) + 'px' }"
                >
                  <div class="w-72 bg-slate-900/95 border border-slate-700 rounded-3xl shadow-[0_20px_50px_rgba(0,0,0,0.5)] backdrop-blur-xl overflow-hidden flex flex-col animate-tooltip-in">
                    <!-- Unknown Dynamic Zone Node Content -->
                    <div v-if="(hoveredNode.isUnknown || hoveredNode.label === '?') && hoveredNode.isDynamic" class="p-6 bg-slate-950 flex flex-col items-center text-center">
                      <div class="w-14 h-14 rounded-full border-2 border-violet-500/60 bg-violet-950/40 flex items-center justify-center mb-3 animate-pulse">
                        <span class="text-2xl font-black text-violet-300">✦ ?</span>
                      </div>
                      <h3 class="text-base font-bold text-violet-200 mb-1 uppercase tracking-widest">Uncharted Dynamic Zone</h3>
                      <div v-if="hoveredNode.dynamicZone" class="flex flex-wrap items-center justify-center gap-1.5 mb-2">
                        <span class="text-[10px] px-2 py-0.5 rounded-full bg-violet-500/20 text-violet-300 border border-violet-500/30 font-bold uppercase">
                          {{ hoveredNode.dynamicZone.danger_level || 'medium' }} danger
                        </span>
                        <span class="text-[10px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700 font-mono">
                          Max Depth {{ hoveredNode.dynamicZone.max_depth || 3 }}
                        </span>
                      </div>
                      <p class="text-xs text-slate-300 italic leading-relaxed">
                        "{{ hoveredNode.dynamicZone?.theme || mysteriousSaying }}"
                      </p>
                    </div>

                    <!-- Unknown Node Content -->
                    <div v-else-if="hoveredNode.isUnknown || hoveredNode.label === '?'" class="p-8 bg-black flex flex-col items-center text-center">
                      <div class="w-16 h-16 rounded-full border-2 border-slate-800 flex items-center justify-center mb-4 animate-pulse">
                        <span class="text-4xl font-black text-slate-600">?</span>
                      </div>
                      <h3 class="text-lg font-bold text-white mb-2 uppercase tracking-widest">Terra Incognita</h3>
                      <p class="text-sm text-slate-400 italic leading-relaxed">
                        "{{ mysteriousSaying }}"
                      </p>
                    </div>

                    <!-- Known Node Content -->
                    <template v-else>
                      <!-- Image Area -->
                      <div v-if="hoveredNode.imageUrl" class="h-40 w-full relative">
                        <img :src="getImageUrl(hoveredNode.imageUrl)" class="absolute inset-0 w-full h-full object-cover" />
                        <div class="absolute inset-0 bg-gradient-to-t from-slate-900 via-transparent to-transparent"></div>
                      </div>

                      <!-- Content -->
                      <div class="p-5 bg-slate-900">
                        <div class="flex items-center justify-between mb-2">
                          <span class="text-sm font-bold text-white uppercase tracking-wider">{{ hoveredNode.label || hoveredNode.id }}</span>
                          <div class="flex gap-1.5">
                            <span v-if="hoveredNode.isDynamic" class="text-xxs px-1.5 py-0.5 rounded border border-violet-500/40 bg-violet-500/15 text-violet-300 font-mono uppercase">
                              Dynamic
                            </span>
                            <span class="text-xxs px-1.5 py-0.5 rounded border border-emerald-500/30 text-emerald-400 font-mono uppercase">
                              Room
                            </span>
                          </div>
                        </div>
                        <p class="text-xs text-slate-400 leading-relaxed italic line-clamp-4">
                          {{ (hoveredNode.description && hoveredNode.description.trim()) ? hoveredNode.description : 'Explore closer to learn more about this area...' }}
                        </p>
                      </div>
                    </template>
                  </div>
                </div>
              </Transition>
            </Teleport>

            <!-- EXIT HOVER TOOLTIP -->
            <Teleport to="body">
              <Transition name="tooltip">
                <div 
                  v-if="hoveredExit" 
                  class="fixed z-[110] pointer-events-none transition-all duration-75"
                  :style="{ left: (hoveredExitPos.x + 20) + 'px', top: (hoveredExitPos.y - 40) + 'px' }"
                >
                  <div class="w-64 bg-slate-900/95 border border-slate-700 rounded-2xl shadow-[0_20px_50px_rgba(0,0,0,0.5)] backdrop-blur-xl overflow-hidden flex flex-col p-4 animate-tooltip-in">
                    <div class="flex items-center justify-between mb-2 pb-2 border-b border-slate-800">
                      <span class="text-xs font-black uppercase text-slate-400 tracking-wider">Exit Connection</span>
                      <div class="flex items-center gap-1">
                        <span
                          v-if="hoveredExit.isDynamic"
                          class="text-[9px] px-2 py-0.5 rounded-full font-black uppercase tracking-tight bg-violet-500/20 text-violet-300 border border-violet-500/30"
                        >
                          Dynamic Zone
                        </span>
                        <span 
                          class="text-[9px] px-2 py-0.5 rounded-full font-black uppercase tracking-tight"
                          :class="hoveredExit.isLocked || hoveredExit.closed ? 'bg-amber-500/20 text-amber-400 border border-amber-500/30' : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'"
                        >
                          {{ hoveredExit.isLocked ? 'Locked' : hoveredExit.closed || 'Unlocked' }}
                        </span>
                      </div>
                    </div>
                    <p class="text-xs font-bold text-white mb-1 uppercase tracking-tight">{{ hoveredExit.label }}</p>
                    <p v-if="hoveredExit.isDynamic && hoveredExit.dynamicZone" class="text-[10px] text-violet-300 mb-1">
                      Danger: {{ hoveredExit.dynamicZone.danger_level || 'medium' }} • Max Depth: {{ hoveredExit.dynamicZone.max_depth || 3 }}
                    </p>
                    <div class="text-[10px] text-slate-400 mt-1 flex items-center gap-1.5">
                      <span>{{ hoveredExit.from }}</span>
                      <svg xmlns="http://www.w3.org/2000/svg" class="h-3 w-3 text-slate-600" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M14 5l7 7m0 0l-7 7m7-7H3" />
                      </svg>
                      <span class="text-white">{{ hoveredExit.to }}</span>
                    </div>
                    <p v-if="hoveredExit.isLocked" class="text-[10px] text-amber-400 mt-2 italic">
                      <i class="ra ra-key mr-1"></i> Check room options to find a way to unlock this exit.
                    </p>
                  </div>
                </div>
              </Transition>
            </Teleport>
          </div>

          <!-- Regions and fast travel points -->
          <MapTravelPanel
            v-if="gameId"
            :open="open"
            :game-id="gameId"
            :regions="mapData?.sections || []"
            :current-region-id="mapData?.current_section_id || null"
            @travel="(sceneId, minutes) => emit('travel', sceneId, minutes)"
          />

          <!-- Footer hint -->
          <div class="tw-dialog-divider tw-muted px-4 sm:px-8 py-2 sm:py-3 border-t text-sm sm:text-xs [@media(max-height:480px)]:!hidden flex justify-between items-center gap-2 shrink-0">
            <div class="flex gap-3 sm:gap-4 min-w-0">
              <span class="whitespace-nowrap"><i class="ra ra-plain-dagger mr-1"></i> Drag to pan</span>
              <span class="hidden sm:inline whitespace-nowrap"><i class="ra ra-scroll-unfurled mr-1"></i> Scroll to zoom</span>
              <span class="sm:hidden whitespace-nowrap"><i class="ra ra-hand mr-1"></i> Pinch to zoom</span>
            </div>
            <span class="hidden sm:inline truncate">Tip: hover over rooms and exit circles for details • rendered dynamically</span>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
/* The map table stays dark in every skin (the overlay color), so edges and room cards read well. */
/* Scaled up so the blur does not fade out at the edges. */
.map-scene-backdrop {
  background-size: cover;
  background-position: center;
  filter: blur(2px) brightness(0.7) saturate(0.9);
  transform: scale(1.02);
}

.bg-radial-gradient {
  background: radial-gradient(
    circle at center,
    color-mix(in srgb, var(--tw-overlay-bg) 80%, #ffffff 6%) 0%,
    var(--tw-overlay-bg) 100%
  );
}

.tw-map-tool:hover {
  background: color-mix(in srgb, var(--tw-accent) 20%, transparent);
  color: var(--tw-accent-soft);
}

.will-change-transform {
  will-change: transform;
}

/* Tooltip Animations */
.tooltip-enter-active, .tooltip-leave-active { transition: opacity 0.15s ease, transform 0.15s ease; }
.tooltip-enter-from, .tooltip-leave-to { opacity: 0; transform: scale(0.96) translateY(4px); }

.animate-tooltip-in {
  animation: toolTipIn 0.25s cubic-bezier(0.16, 1, 0.3, 1);
}

@keyframes toolTipIn {
  from { opacity: 0; transform: translateY(6px) scale(0.97); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.animate-modal-in {
  animation: modalIn 0.3s cubic-bezier(0.16, 1, 0.3, 1);
}

@keyframes modalIn {
  from {
    opacity: 0;
    transform: scale(0.97) translateY(8px);
  }
  to {
    opacity: 1;
    transform: scale(1) translateY(0);
  }
}

svg {
  filter: drop-shadow(0 0 8px rgba(0,0,0,0.5));
}
</style>
