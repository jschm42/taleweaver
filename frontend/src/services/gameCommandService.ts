import { stackReference } from '@/components/game/sheet/itemStack'
import type { CompanionSheet } from '@/types'
import { hasSwitchConfig, isDedicatedSwitch } from '@/components/game/immersive/switchState'
import { timeSkipOf } from '@/utils/timeSkip'
export type UiPanelCommand = 'map' | 'sheet' | 'quests'

export type SpecialGameCommand =
  | 'hint'
  | 'debugRevealMap'
  | 'debugSession'

export type ContextMenuItem = {
  label: string
  action: string
}

export type ContextMenuModel = {
  title: string
  items: ContextMenuItem[]
}

const OPEN_CONTAINER_PREFIX = '[OPEN_CONTAINER] '
const OPEN_TEXT_LOG_PREFIX = '[OPEN_TEXT_LOG] '
const PREFILL_SAY_TO_PREFIX = '[PREFILL_SAY_TO] '
const FLIP_SWITCH_PREFIX = '[FLIP_SWITCH] '
const COMBINE_WITH_PREFIX = '[COMBINE_WITH] '
/** Context menu action that opens the hero dialog on the companion's page (GameView). */
export const OPEN_COMPANION_SHEET_PREFIX = '[OPEN_COMPANION_SHEET] '
/** Context menu action that opens the Give dialog for an NPC (handled in GameView). */
export const GIVE_TO_PREFIX = '[GIVE_TO] '
/** Opens the Recruit dialog of a companion NPC that wants an item (recruit_mode ITEM). */
export const RECRUIT_PREFIX = '[RECRUIT] '
/** Context menu action that asks how many of a group or stack to move (GameView, QuantityRequest). */
export const QUANTITY_PREFIX = '[QUANTITY] '

export interface QuantityRequest {
  name: string
  verb: string
  command: string
  /** Most the player can choose. */
  count: number
  /** One ID per piece, or the single ID of a stack. */
  ids: string[]
  stack: boolean
}

/** Player command for the chosen number of pieces: `/drop_items A, B` or `/drop_items COINS*5`. */
export function quantityCommand(request: QuantityRequest, count: number): string {
  const amount = Math.max(1, Math.min(Math.trunc(count) || 1, request.count))
  const refs = request.stack ? [stackReference(request.ids[0], amount)] : request.ids.slice(0, amount)
  return `${request.command} ${refs.join(', ')}`
}

/** Menu entry "Drop multiple (12)…" for more than one piece; part of a stack for any command. */
const quantityEntry = (item: any, verb: string, command: string, label: string): ContextMenuItem[] => {
  const count = Number(item?.group_count) || 0
  const ids = Array.isArray(item?.group_item_ids) ? item.group_item_ids : []
  if (count < 2 || !ids.length || item.equipped_slot) return []
  const request: QuantityRequest = { name: item.name || item.id, verb, command, count, ids, stack: Boolean(item.is_stack) }
  return [{ label: `${label} (${count})…`, action: `${QUANTITY_PREFIX}${JSON.stringify(request)}` }]
}

/** Opens the dialog of an item that lets time pass or turns it back (handled in GameView). */
export const TIME_SKIP_PREFIX = '[TIME_SKIP] '

/** First entry of a bed's or an hourglass's menu. */
const timeSkipEntries = (item: any): ContextMenuItem[] =>
  timeSkipOf(item) ? [{ label: 'Use', action: `${TIME_SKIP_PREFIX}${item.id || item.name}` }] : []

export const isContainerEntity = (entity: any): boolean => {
  if (!entity) return false
  return ['CONTAINER', 'CONTAINER_SWITCH'].includes(String(entity.item_type || '').toUpperCase())
}

export const isItemTakeLocked = (entity: any): boolean => {
  if (!entity || isContainerEntity(entity)) return false
  const itemType = String(entity.item_type || '').toUpperCase()
  if (itemType === 'SWITCH' || itemType === 'CONSTRUCTABLE') return false
  if (typeof entity.locked === 'boolean') return entity.locked
  return Boolean(entity.metadata_json?.locked === true)
}

const isReadableEntity = (entity: any): boolean => {
  if (!entity) return false
  const itemType = String(entity.item_type || entity.metadata_json?.item_type || '').toUpperCase()
  if (itemType === 'READABLE') return true
  const metadata = (entity.metadata_json && typeof entity.metadata_json === 'object') ? entity.metadata_json : {}
  return Boolean(entity.text_log_content || metadata.text_log_content)
}

const isConsumableEntity = (entity: any): boolean => {
  if (!entity) return false
  return String(entity.item_type || '').toUpperCase() === 'CONSUMABLE'
}

const isPortableEntity = (entity: any): boolean => {
  if (!entity) return false
  return entity.is_portable !== false
}

const isLockedContainer = (entity: any): boolean => isContainerEntity(entity) && Boolean(entity?.locked)

const isStationaryEntity = (entity: any): boolean => {
  if (!entity) return false
  return String(entity.movement_type || '').toUpperCase() === 'STATIONARY'
}

/**
 * Whether the player may start a fight with this target. An NPC whose "NPC can be damaged" is
 * off (stored as is_killable) cannot be fought, like one that is not attackable.
 */
function canBeAttacked(entity: any): boolean {
  return entity?.is_attackable !== false && entity?.is_killable !== false
}

export const gameCommandService = {
  resolveUiPanelCommand(normalized: string): UiPanelCommand | null {
    if (normalized === '/map') return 'map'
    if (normalized === '/sheet' || normalized === '/inventory') return 'sheet'
    if (normalized === '/quests') return 'quests'
    return null
  },

  resolveSpecialCommand(normalized: string): SpecialGameCommand | null {
    switch (normalized) {
      case '/hint':
      case '/hints':
      case '/walkthrough':
      case '/walkthrough reveal':
        return 'hint'
      case '/debug reveal_map':
        return 'debugRevealMap'
      case '/debug session':
        return 'debugSession'
      default:
        return null
    }
  },

  isAllowedCombatCommand(content: string): boolean {
    const msg = content.trim().toLowerCase()
    return (
      msg === 'attack'
      || msg === '/attack'
      || msg.startsWith('attack ')
      || msg.startsWith('/attack ')
      || msg === 'rest'
      || msg === '/rest'
      || msg === 'wait'
      || msg === '/wait'
      || msg === 'recover'
      || msg === '/recover'
      || msg === 'skip'
      || msg === '/skip'
      || msg === 'run'
      || msg === '/run'
      || msg.startsWith('/consume ')
      || msg.startsWith('/special ')
      || msg.startsWith('special ')
      || msg.startsWith('/cast ')
      || msg.startsWith('cast ')
    )
  },

  resolveEntityActionCommand(actionId: string, entity: any): { command: string | null; errorMessage: string | null } {
    const targetName = entity?.name || entity?.id
    if (!targetName) {
      return { command: null, errorMessage: null }
    }

    const isDefeatedNpc = entity?.entity_type === 'NPC' && (entity?.is_defeated === true || entity?.hp === 0)
    if (isDefeatedNpc && actionId !== 'inspect') {
      return { command: null, errorMessage: 'This enemy is defeated. Only inspect is available.' }
    }

    switch (actionId) {
      case 'talk':
        return { command: `/say Hello, ${targetName}.`, errorMessage: null }
      case 'inspect':
        return { command: `/inspect ${targetName}`, errorMessage: null }
      case 'open':
        return { command: `/open ${targetName}`, errorMessage: null }
      case 'read':
        return { command: `/read ${targetName}`, errorMessage: null }
      case 'take':
        return { command: `/take ${targetName}`, errorMessage: null }
      case 'attack':
        if (!canBeAttacked(entity)) {
          return { command: null, errorMessage: 'You cannot attack this target.' }
        }
        return { command: `/attack ${targetName}`, errorMessage: null }
      case 'push':
        return { command: `/push ${targetName}`, errorMessage: null }
      case 'pull':
        return { command: `/pull ${targetName}`, errorMessage: null }
      default:
        return { command: `${actionId} ${targetName}`, errorMessage: null }
    }
  },

  shouldAutoTakeOnEntityClick(entity: any): boolean {
    return (
      entity?.entity_type === 'OBJECT' &&
      entity?.is_portable !== false &&
      !isContainerEntity(entity) &&
      !isDedicatedSwitch(entity) &&
      !isItemTakeLocked(entity)
    )
  },

  buildContextMenu(entity: any, _ruleMode?: string): ContextMenuModel | null {
    const items: ContextMenuItem[] = []
    let title = entity?.name || 'Action'

    if (entity?.id === 'PLAYER') {
      title = 'You'
      items.push({ label: 'Inspect', action: '/sheet' })
      items.push({ label: 'Rest', action: '/rest' })
    } else if (entity?.entity_type === 'NPC') {
      items.push({ label: 'Talk', action: `${PREFILL_SAY_TO_PREFIX}${entity.name || ''}` })
      items.push({ label: 'Greet', action: `/greet ${entity.name}` })
      // The companion's Inspect opens the hero dialog on its page, like the protagonist's.
      items.push(entity?.is_companion === true
        ? { label: 'Inspect', action: `${OPEN_COMPANION_SHEET_PREFIX}${entity.id}` }
        : { label: 'Inspect', action: `/inspect ${entity.name}` })
      const isDefeatedNpc = entity?.is_defeated === true || entity?.hp === 0
      if (!isDefeatedNpc) {
        items.push({ label: 'Give', action: `${GIVE_TO_PREFIX}${entity.id || entity.name}` })
      }
      // Recruitable companions: join at once, or open the dialog that asks for an item.
      if (!isDefeatedNpc && entity?.is_recruitable === true) {
        items.push(entity.recruit_mode === 'ITEM'
          ? { label: 'Recruit', action: `${RECRUIT_PREFIX}${entity.id}` }
          : { label: 'Recruit', action: `/recruit ${entity.id}` })
      }
      // The active companion takes orders: stay behind here, or come along again.
      if (!isDefeatedNpc && entity?.is_companion === true) {
        items.push(entity.companion_following === false
          ? { label: 'Follow me', action: '/companion follow' }
          : { label: 'Stay here', action: '/companion wait' })
      }
      if (!isDefeatedNpc && canBeAttacked(entity)) {
        items.push({ label: 'Attack', action: `/attack ${entity.name}` })
      }
    } else if (entity?.entity_type === 'SCENE') {
      items.push({ label: 'Search', action: '/search' })
      items.push({ label: 'Look around', action: '/look' })
    } else if (entity?.entity_type === 'OBJECT' || entity?.entity_type === 'ITEM') {
      items.push(...timeSkipEntries(entity))
      items.push({ label: 'Inspect', action: `/inspect ${entity.name}` })

      // Portable switches (e.g. a remote) can be carried and still be flipped from the inventory.
      if (isPortableEntity(entity) && !isContainerEntity(entity) && !isItemTakeLocked(entity)) {
        items.push({ label: 'Take', action: `/take ${entity.name}` })
      }

      if (!isStationaryEntity(entity)) {
        items.push({ label: 'Pull', action: `/pull ${entity.name}` })
        items.push({ label: 'Push', action: `/push ${entity.name}` })
      }

      if (isConsumableEntity(entity)) {
        items.push({ label: 'Consume', action: `/consume ${entity.name}` })
      }

      if (isContainerEntity(entity)) {
        items.push({ label: 'Open', action: `${OPEN_CONTAINER_PREFIX}${entity.id || entity.name}` })
      }

      if (isReadableEntity(entity)) {
        items.push({ label: 'Read', action: `${OPEN_TEXT_LOG_PREFIX}${entity.id || entity.name}` })
      }

      if (hasSwitchConfig(entity) && !isLockedContainer(entity)) {
        items.push({ label: 'Switch / Flip', action: `${FLIP_SWITCH_PREFIX}${entity.id || entity.name}` })
      }
      if (!isDedicatedSwitch(entity)) {
        items.push({ label: 'Combine', action: `${COMBINE_WITH_PREFIX}${entity.id || entity.name}` })
      }
    }

    if (items.length === 0) return null
    return { title, items }
  },

  buildInventoryContextMenu(
    item: any,
    _ruleMode?: string,
    companion?: CompanionSheet | null,
  ): ContextMenuModel | null {
    const items: ContextMenuItem[] = []
    const title = item?.name || 'Item'

    // An item the companion carries (its page of the hero dialog): only take it back.
    if (item?.held_by_companion === true) {
      const holder = companion?.name || 'your companion'
      const some = item.is_stack ? quantityEntry(item, 'Take', '/companion_take', 'Take some') : []
      return { title, items: [{ label: `Take from ${holder}`, action: `/companion_take ${item.id || item.name}` }, ...some] }
    }

    items.push(...timeSkipEntries(item))
    const isEquippable = !!item.slot || (item.wearable_slots && item.wearable_slots.length > 0)
    const isEquipped = !!item.equipped_slot

    if (isEquippable) {
      if (isEquipped) {
        items.push({ label: 'Unequip', action: `/unequip ${item.equipped_slot}` })
      } else {
        items.push({ label: 'Equip', action: `/equip ${item.name}` })
      }
    } else if (isConsumableEntity(item)) {
      items.push({ label: 'Consume', action: `/consume ${item.name}` })
    }

    if (isContainerEntity(item)) {
      items.push({ label: 'Open', action: `${OPEN_CONTAINER_PREFIX}${item.id || item.name}` })
    }

    if (isReadableEntity(item)) {
      items.push({ label: 'Read', action: `${OPEN_TEXT_LOG_PREFIX}${item.id || item.name}` })
    }

    if (hasSwitchConfig(item) && !isLockedContainer(item)) {
      items.push({ label: 'Switch / Flip', action: `${FLIP_SWITCH_PREFIX}${item.id || item.name}` })
    }

    items.push({ label: 'Combine', action: `${COMBINE_WITH_PREFIX}${item.id || item.name}` })
    items.push({ label: 'Drop', action: `/drop ${item.id || item.name}` })
    items.push(...quantityEntry(item, 'Drop', '/drop_items', 'Drop multiple'))
    // Quest items stay with the protagonist (the server refuses the handover too).
    if (companion?.present && !companion.is_defeated && !isEquipped && !item.quest_item) {
      items.push({ label: `Give to ${companion.name}`, action: `/companion_give ${item.id || item.name}` })
      if (item.is_stack) items.push(...quantityEntry(item, 'Give', '/companion_give', 'Give some'))
    }
    items.push({ label: 'Inspect', action: `/inspect ${item.name}` })

    return items.length > 0 ? { title, items } : null
  },
}
