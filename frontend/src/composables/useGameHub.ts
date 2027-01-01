import { computed, onBeforeUnmount, onMounted, ref, type Ref, type WritableComputedRef } from 'vue'

/**
 * The game hub: one full-screen dialog that holds the pages the action bar opens (hero, quests,
 * map, log, guide, memories). Only one page is open at a time; `activeTab` null means closed.
 * The views keep their own open flags (`showSheet`, `showMap`, ...) as views of `activeTab`, so
 * code that opened or closed a single dialog keeps working.
 */
export type HubTabId = 'hero' | 'quests' | 'map' | 'log' | 'guide' | 'memories'

export const HUB_TAB_IDS: readonly HubTabId[] = ['hero', 'quests', 'map', 'log', 'guide', 'memories']

/**
 * Keys that open a page: plain while no text field has focus, with Alt anywhere. They avoid the
 * game's other keys (V, B, T push-to-talk, Space speech, Alt+L listening).
 */
export const HUB_SHORTCUTS: Readonly<Record<HubTabId, string>> = {
  hero: 'C',
  quests: 'Q',
  map: 'M',
  log: 'J',
  guide: 'G',
  memories: 'R',
}

/** The inventory key opens the hero page on its inventory tab. */
export const HUB_INVENTORY_SHORTCUT = 'I'

/** The hint key calls Buzz (useBuzzHint), who is not a page of the hub. */
export const HINT_SHORTCUT = 'H'

/** What a key opens: a page, the hero page's inventory tab or Buzz. */
export type HubShortcutTarget = HubTabId | 'inventory' | 'hint'

export interface GameHub {
  activeTab: Ref<HubTabId | null>
  /** Open flag of one page; setting it false closes the hub only while that page is shown. */
  flag: (tab: HubTabId) => WritableComputedRef<boolean>
  close: () => void
}

export function useGameHub(): GameHub {
  const activeTab = ref<HubTabId | null>(null)

  function flag(tab: HubTabId): WritableComputedRef<boolean> {
    return computed({
      get: () => activeTab.value === tab,
      set: (open: boolean) => {
        if (open) {
          activeTab.value = tab
        } else if (activeTab.value === tab) {
          activeTab.value = null
        }
      },
    })
  }

  function close(): void {
    activeTab.value = null
  }

  return { activeTab, flag, close }
}

/** What a key opens, or null. */
export function hubShortcutTarget(key: string): HubShortcutTarget | null {
  const upper = key.length === 1 ? key.toUpperCase() : ''
  if (!upper) return null
  if (upper === HUB_INVENTORY_SHORTCUT) return 'inventory'
  if (upper === HINT_SHORTCUT) return 'hint'
  const match = HUB_TAB_IDS.find((tab) => HUB_SHORTCUTS[tab] === upper)
  return match ?? null
}

/** True while the player types: plain-letter shortcuts must not steal those keys. */
export function isTypingTarget(target: EventTarget | null): boolean {
  if (!target || typeof (target as HTMLElement).tagName !== 'string') return false
  const element = target as HTMLElement
  if (element.isContentEditable) return true
  const tag = element.tagName
  if (tag === 'TEXTAREA' || tag === 'SELECT') return true
  if (tag !== 'INPUT') return false
  const type = ((element as HTMLInputElement).type || 'text').toLowerCase()
  return !['checkbox', 'radio', 'button', 'submit', 'range', 'reset'].includes(type)
}

export interface HubKeyEvent {
  key: string
  code?: string
  altKey: boolean
  ctrlKey: boolean
  metaKey: boolean
  shiftKey: boolean
  repeat?: boolean
  target: EventTarget | null
}

/**
 * The page a key press asks for. Alt+letter works everywhere (also in the chat input), a plain
 * letter only outside text fields. Alt is read from the physical key (`code`), since Alt+letter
 * types special characters on some layouts.
 */
export function resolveHubShortcut(event: HubKeyEvent): HubShortcutTarget | null {
  if (event.ctrlKey || event.metaKey || event.shiftKey || event.repeat) return null
  if (event.altKey) {
    const fromCode = event.code?.startsWith('Key') ? event.code.slice(3) : event.key
    return hubShortcutTarget(fromCode)
  }
  if (isTypingTarget(event.target)) return null
  return hubShortcutTarget(event.key)
}

export interface HubShortcutOptions {
  activeTab: Ref<HubTabId | null>
  /** Opens a page; `sheetTab` asks the hero page for one of its tabs. */
  open: (tab: HubTabId, sheetTab?: 'inventory') => void
  close: () => void
  /** Calls Buzz. */
  openHint: () => void
  /** True while another layer (fight, cut-scene, settings, ...) owns the keyboard. */
  blocked: () => boolean
}

/** Listens for the page keys while the game view is mounted; the open page's key closes it. */
export function useHubShortcuts(options: HubShortcutOptions): void {
  function onKeydown(event: KeyboardEvent): void {
    if (event.defaultPrevented) return
    const target = resolveHubShortcut(event)
    if (!target || options.blocked()) return
    event.preventDefault()
    if (target === 'inventory') {
      options.open('hero', 'inventory')
      return
    }
    if (target === 'hint') {
      options.openHint()
      return
    }
    if (options.activeTab.value === target) {
      options.close()
      return
    }
    options.open(target)
  }

  onMounted(() => window.addEventListener('keydown', onKeydown))
  onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
}
