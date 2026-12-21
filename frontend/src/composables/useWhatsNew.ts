import { ref, watch, type Ref } from 'vue'
import { authState } from '@/store/auth'
import { onboardingState } from '@/store/onboarding'
import { setupWizardState } from '@/store/setupWizard'
import { hasUnreadNews, loadWhatsNew, markNewsSeen, whatsNewState } from '@/store/whatsNew'

/**
 * Opens the "What's new" dialog once for unread notes. A user in the first-login wizard is new
 * and has nothing to catch up on: the notes count as read. `blocked` keeps it closed while
 * another dialog needs an answer.
 */
export function useWhatsNew(blocked: Ref<boolean>): { openNews: () => void; closeNews: () => void } {
  const handled = ref(false)

  const wizard = (): { isLoaded: boolean; isOpen: boolean } =>
    authState.user?.role === 'admin' ? setupWizardState : onboardingState

  watch(
    () => [authState.user?.id, wizard().isLoaded, wizard().isOpen, blocked.value] as const,
    ([userId, isLoaded, wizardOpen, isBlocked]) => {
      if (!userId || !isLoaded || isBlocked || handled.value) return
      handled.value = true
      loadWhatsNew(userId)
      if (!hasUnreadNews.value) return
      if (wizardOpen) markNewsSeen(userId)
      else whatsNewState.isOpen = true
    },
    { immediate: true },
  )

  function closeNews(): void {
    whatsNewState.isOpen = false
    if (authState.user?.id) markNewsSeen(authState.user.id)
  }

  return { openNews: () => { whatsNewState.isOpen = true }, closeNews }
}
