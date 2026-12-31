import { computed, ref, watch, type Ref } from 'vue'
import { useTouchInput } from '@/composables/useViewport'
import { gameCommandService } from '@/services/gameCommandService'
import { isConsumableEntity, normalizeHoverEntity } from '@/services/hoverEntityService'
import { sheetTalents, talentAcceptsEntity, talentCommand, talentCostLabel, talentUsesLeft } from '@/utils/talents'

type ContextMenuState = {
  x: number
  y: number
  items: any[]
  title: string
} | null

type UseGameInteractionStateOptions = {
  isActionInputBlocked: Ref<boolean>
  ruleMode: Ref<string | undefined>
  npcMetadata: Ref<Record<string, any>>
  npcEntities?: Ref<any[]>
  playerSheet?: Ref<any>
  handlePlayerInput: (content: string) => Promise<void>
  onAction?: () => void
  onDirectAction?: (action: string) => boolean
}

export function useGameInteractionState(options: UseGameInteractionStateOptions) {
  const {
    isActionInputBlocked,
    ruleMode,
    npcMetadata,
    npcEntities,
    playerSheet,
    handlePlayerInput,
    onAction,
    onDirectAction,
  } = options

  const hoveredEntity = ref<any>(null)
  const mousePos = ref({ x: 0, y: 0 })
  const tooltipImageFailed = ref(false)
  const contextMenu = ref<ContextMenuState>(null)

  const tooltipStyle = computed(() => {
    if (!hoveredEntity.value) return {}
    const OFFSET = 20
    const VERTICAL_LIFT = 34
    const EDGE_GAP = 8
    const mx = mousePos.value.x
    const my = mousePos.value.y
    const viewportWidth = window.innerWidth
    const viewportHeight = window.innerHeight
    const tooltipWidth = Math.max(260, Math.min(320, viewportWidth - EDGE_GAP * 2))

    const availableBelow = Math.max(0, viewportHeight - my - OFFSET - EDGE_GAP)
    const availableAbove = Math.max(0, my - OFFSET - EDGE_GAP)
    const renderAbove = availableBelow < 300 && availableAbove > availableBelow

    // Flip left if tooltip would overflow right edge
    const x = mx + OFFSET + tooltipWidth > viewportWidth
      ? mx - tooltipWidth - OFFSET
      : mx + OFFSET

    const maxLeft = Math.max(EDGE_GAP, viewportWidth - tooltipWidth - EDGE_GAP)
    const clampedLeft = Math.min(Math.max(EDGE_GAP, x), maxLeft)

    const style: Record<string, string> = {
      left: `${clampedLeft}px`,
      width: `${tooltipWidth}px`,
      maxWidth: `calc(100vw - ${EDGE_GAP * 2}px)`,
      maxHeight: `${Math.max(220, (renderAbove ? availableAbove : availableBelow))}px`,
    }

    if (renderAbove) {
      style.bottom = `${Math.max(EDGE_GAP, viewportHeight - my + 10 + VERTICAL_LIFT)}px`
      style.top = 'auto'
    } else {
      style.top = `${Math.max(EDGE_GAP, my + 10 - VERTICAL_LIFT)}px`
      style.bottom = 'auto'
    }
    return style
  })

  const isConsumableHover = computed(() => isConsumableEntity(hoveredEntity.value))

  // A tap also fires mouseenter: the hover card would cover the menu or dialog it opened.
  const isTouch = useTouchInput()

  const handleHover = (ent: any, event: MouseEvent) => {
    if (isTouch.value) return
    tooltipImageFailed.value = false
    hoveredEntity.value = normalizeHoverEntity(ent)
    mousePos.value = { x: event.clientX, y: event.clientY }
  }

  const handleChatNpcHover = (name: string, event: MouseEvent) => {
    if (isTouch.value) return
    const normalizedName = String(name || '').trim().toLowerCase()
    if (!normalizedName) return

    const sheet = playerSheet?.value
    if (sheet) {
      const sheetName = String(sheet.name || '').trim().toLowerCase()
      if (normalizedName === 'you' || normalizedName === sheetName || normalizedName === `you (${sheetName})`) {
        const playerEntity = {
          id: 'PLAYER',
          name: sheet.name ? `You (${sheet.name})` : 'You',
          entity_type: 'NPC',
          description: sheet.description || 'Your hero character.',
          teaser: sheet.teaser || '',
          image_url: sheet.profile_image || null,
          role: sheet.role || 'Hero',
          hp: sheet.hp,
          max_hp: sheet.max_hp,
          mana: sheet.mana,
          max_mana: sheet.max_mana,
          stamina: sheet.stamina,
          max_stamina: sheet.max_stamina,
          inventory: sheet.inventory || [],
          stats: sheet.stats,
        }
        tooltipImageFailed.value = false
        hoveredEntity.value = normalizeHoverEntity(playerEntity)
        mousePos.value = { x: event.clientX, y: event.clientY }
        return
      }
    }

    const fromEntities = (npcEntities?.value || []).find((entity: any) => {
      const entityName = String(entity?.name || '').trim().toLowerCase()
      const entityId = String(entity?.id || '').trim().toLowerCase()
      return entityName === normalizedName || entityId === normalizedName
    })

    let metadata = npcMetadata.value[name]
    if (!metadata) {
      metadata = Object.entries(npcMetadata.value || {}).find(([key, value]) => {
        const keyMatch = String(key || '').trim().toLowerCase() === normalizedName
        const valueNameMatch = String((value as any)?.name || '').trim().toLowerCase() === normalizedName
        return keyMatch || valueNameMatch
      })?.[1]
    }

    const mergedNpc = fromEntities
      ? { ...(metadata || {}), ...fromEntities, entity_type: 'NPC' }
      : metadata
        ? { ...metadata, entity_type: 'NPC' }
        : { name, entity_type: 'NPC' }

    tooltipImageFailed.value = false
    hoveredEntity.value = normalizeHoverEntity(mergedNpc)
    mousePos.value = { x: event.clientX, y: event.clientY }
  }

  /** "Use <talent>" entries for every unlocked talent that can target ``entity``. */
  const talentMenuItems = (entity: any, entityType: string) => {
    const sheet = playerSheet?.value
    if (!entity?.id || !sheet) return []
    return sheetTalents(sheet)
      .filter((t) => talentAcceptsEntity(t, entityType))
      .filter((t) => talentUsesLeft(t, sheet.talent_uses) !== 0 && (Number(sheet[t.cost_type]) || 0) >= t.cost)
      .map((t) => ({ label: `✨ ${t.name} (${talentCostLabel(t)})`, action: talentCommand(t.id, String(entity.id)) }))
  }

  const onTooltipImageError = (): void => {
    tooltipImageFailed.value = true
  }

  const openContextMenu = (entity: any, event: MouseEvent) => {
    if (isActionInputBlocked.value) return

    const menu = gameCommandService.buildContextMenu(entity, ruleMode.value)
    if (!menu) return

    const entityType = String(entity?.entity_type || '').toUpperCase() === 'NPC' ? 'NPC' : 'OBJECT'
    contextMenu.value = {
      x: event.clientX,
      y: event.clientY,
      items: [...menu.items, ...talentMenuItems(entity, entityType)],
      title: menu.title,
    }

    hoveredEntity.value = null
  }

  const openInventoryContextMenu = (item: any, event: MouseEvent) => {
    if (isActionInputBlocked.value) return

    const menu = gameCommandService.buildInventoryContextMenu(
      item,
      ruleMode.value,
      playerSheet?.value?.companion ?? null,
    )
    if (!menu) return

    contextMenu.value = {
      x: event.clientX,
      y: event.clientY,
      items: [...menu.items, ...talentMenuItems(item, 'OBJECT')],
      title: menu.title,
    }

    hoveredEntity.value = null
  }

  const handleMenuSelect = async (item: any) => {
    if (isActionInputBlocked.value) return
    const action = item.action
    contextMenu.value = null

    if (typeof action === 'string' && onDirectAction?.(action)) {
      return
    }

    if (onAction) onAction()
    await handlePlayerInput(action)
  }

  watch(() => hoveredEntity.value?.image_url, () => {
    tooltipImageFailed.value = false
  })

  return {
    hoveredEntity,
    mousePos,
    tooltipImageFailed,
    contextMenu,
    tooltipStyle,
    isConsumableHover,
    handleHover,
    handleChatNpcHover,
    onTooltipImageError,
    openContextMenu,
    openInventoryContextMenu,
    handleMenuSelect,
  }
}
