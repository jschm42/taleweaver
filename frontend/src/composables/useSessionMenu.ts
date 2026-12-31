import { computed, type ComputedRef } from 'vue'
import { Image as ImageIcon, LogOut, PanelTop, Sliders } from 'lucide-vue-next'
import type { DockItem } from '@/components/game/immersive/dockTypes'
import { useCompactDock, useTouchInput } from '@/composables/useViewport'
import { isGameHeaderPinned, toggleGameHeaderPin } from '@/store/layout'

interface SessionMenuActions {
  hasSceneImage: () => boolean
  viewSceneImage: () => void
  openSettings: () => void
  exitSession: () => void
}

/**
 * The header's actions as entries of the dock's More menu. The header itself appears when a mouse
 * reaches the top edge, so without a mouse (phone, tablet) this menu is the way to them.
 */
export function useSessionMenu(actions: SessionMenuActions): ComputedRef<DockItem[]> {
  const isTouch = useTouchInput()
  const isCompact = useCompactDock()

  return computed(() => {
    if (!isTouch.value && !isCompact.value) return []
    const items: DockItem[] = []
    if (actions.hasSceneImage()) {
      items.push({
        id: 'scene-image',
        label: 'Scene Image',
        title: 'View the scene artwork',
        icon: ImageIcon,
        tint: '#fbbf24',
        action: actions.viewSceneImage,
      })
    }
    items.push({
      id: 'settings',
      label: 'Settings',
      title: 'Session settings',
      icon: Sliders,
      tint: '#94a3b8',
      action: actions.openSettings,
    })
    // Tablets have room for the header; on phones it would push the story away.
    if (!isCompact.value) {
      items.push({
        id: 'top-bar',
        label: isGameHeaderPinned.value ? 'Hide Top Bar' : 'Show Top Bar',
        title: 'Keep the bar with chapter, scene and settings at the top',
        icon: PanelTop,
        tint: '#94a3b8',
        action: toggleGameHeaderPin,
      })
    }
    items.push({
      id: 'exit',
      label: 'Leave Game',
      title: 'Return to the portal; the session is saved',
      icon: LogOut,
      tint: '#fb7185',
      action: actions.exitSession,
    })
    return items
  })
}
