<script setup lang="ts">
import { onMounted, onUnmounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { authState, clearAuth } from '@/store/auth'
import { configState, refreshConfig } from '@/store/config'
import { loadWhatsNew, resetWhatsNew } from '@/store/whatsNew'
import { api } from '@/composables/useApi'
import { consumeOidcCode, oidcExchangeErrorMessage } from '@/composables/useOidcExchange'
import { isPublicRoute } from '@/router'
import GlobalHeader from '@/components/GlobalHeader.vue'
import SetupWizardModal from '@/components/setup-wizard/SetupWizardModal.vue'
import UserOnboardingWizard from '@/components/onboarding/UserOnboardingWizard.vue'
import WhatsNewModal from '@/components/common/WhatsNewModal.vue'
import BackendStatusBanner from '@/components/common/BackendStatusBanner.vue'
import UiDialogHost from '@/components/ui/UiDialogHost.vue'
import UiToastHost from '@/components/ui/UiToastHost.vue'

const router = useRouter()
const route = useRoute()

watch(
  () => authState.isAuthenticated,
  (authenticated) => {
    if (authenticated) {
      void loadWhatsNew({ autoOpen: true })
    } else {
      resetWhatsNew()
    }
  },
)

function updateAppHeight() {
  if (typeof window === 'undefined') return
  const vv = window.visualViewport
  const height = vv?.height ?? window.innerHeight
  document.documentElement.style.setProperty('--app-height', `${Math.round(height)}px`)
}

async function checkAuth() {
  // Redeem a one-time OIDC login code before the auth decision. Otherwise the
  // guard sends the browser to /login with the code nested inside ?redirect=...
  // and it is never exchanged.
  try {
    await consumeOidcCode()
  } catch (err) {
    console.error('OIDC exchange failed:', err)
    authState.isInitialized = true
    await router.replace({ name: 'login', query: { auth_error: oidcExchangeErrorMessage(err) } })
    return
  }

  // Always check bootstrap status first to know if we need setup
  let bootstrap = { has_admin: false, has_users: false, app_version: '' }
  try {
    bootstrap = await api.getBootstrapStatus()
    if (bootstrap.app_version) {
      configState.appVersion = bootstrap.app_version
    }
  } catch (e) {
    console.error('Failed to get bootstrap status:', e)
    // If we can't get bootstrap status, it's likely a connectivity issue.
    // Signed-out users wait on the login page, which polls until the backend is up.
    if (!configState.isBackendReachable) {
      router.push(authState.token ? '/error' : '/login')
      authState.isInitialized = true
      return
    }
  }

  if (!authState.token) {
    if (!bootstrap.has_admin) {
      // ONLY redirect to setup if the backend actually told us there's no admin
      if (configState.isBackendReachable) {
        router.push('/setup')
      } else {
        router.push('/error')
      }
    } else {
      // Only redirect to login if we are not already on a public page
      if (!isPublicRoute(route.name)) {
        router.push({ name: 'login', query: { redirect: route.fullPath } })
      }
    }
    authState.isInitialized = true
    return
  }

  try {
    const user = await api.getMe()
    authState.user = user
    authState.isAuthenticated = true
  } catch (err: any) {
    console.error('Initial auth check failed:', err)
    clearAuth()
    // After clearing auth, decide where to go based on bootstrap
    if (!bootstrap.has_admin) {
      router.push('/setup')
    } else {
      router.push('/login')
    }
  } finally {
    authState.isInitialized = true
  }
}

onMounted(async () => {
  updateAppHeight()
  window.addEventListener('resize', updateAppHeight)
  window.addEventListener('orientationchange', updateAppHeight)
  if (window.visualViewport) {
    window.visualViewport.addEventListener('resize', updateAppHeight)
    window.visualViewport.addEventListener('scroll', updateAppHeight)
  }

  await checkAuth()
  if (authState.token) {
    await refreshConfig()
  }

  // Listen for 401 events from useApi
  window.addEventListener('auth-unauthorized', () => {
    clearAuth()
    router.push('/login')
  })
})

onUnmounted(() => {
  window.removeEventListener('resize', updateAppHeight)
  window.removeEventListener('orientationchange', updateAppHeight)
  if (window.visualViewport) {
    window.visualViewport.removeEventListener('resize', updateAppHeight)
    window.visualViewport.removeEventListener('scroll', updateAppHeight)
  }
})
</script>

<template>
  <div class="h-app flex flex-col bg-[#050b14] overflow-hidden">
    <GlobalHeader />
    <main class="flex-1 min-h-0 relative overflow-hidden">
      <RouterView />
    </main>
    <SetupWizardModal />
    <UserOnboardingWizard />
    <WhatsNewModal />
    <BackendStatusBanner />
    <UiDialogHost />
    <UiToastHost />
  </div>
</template>

<style>
/* Global Tailwind-like and RPG styles could go here if not in main.css */
@import '@/assets/main.css';

/* Custom scrollbars for a premium feel */
::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}
::-webkit-scrollbar-track {
  background: rgba(255, 255, 255, 0.02);
}
::-webkit-scrollbar-thumb {
  background: rgba(255, 255, 255, 0.1);
  border-radius: 10px;
}
::-webkit-scrollbar-thumb:hover {
  background: rgba(255, 255, 255, 0.2);
}
</style>

