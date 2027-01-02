<script setup lang="ts">
import { watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import { authState } from '@/store/auth'
import { completeRedirectConnect } from '@/store/openRouter'
import { openSetupWizard, setupWizardState } from '@/store/setupWizard'
import { readConnect } from '@/utils/openRouterConnect'

/** OpenRouter returns here after the sign-in; finishes it and goes back to where it started. */
const route = useRoute()
const router = useRouter()
const origin = readConnect()?.origin ?? 'wizard'

// The assistant may open by itself as soon as the user is known: it must show the right page.
setupWizardState.resumeOpenRouter = origin === 'wizard'

async function finish(): Promise<void> {
  await completeRedirectConnect({ code: String(route.query.code ?? ''), state: String(route.query.state ?? '') })
  if (origin === 'admin') {
    await router.replace({ name: 'admin', query: { section: 'keys' } })
    return
  }
  await router.replace({ name: 'portal' })
  openSetupWizard()
}

const stop = watch(
  () => authState.isInitialized && authState.user?.role,
  (role) => {
    if (!role) return
    queueMicrotask(() => stop())
    void (role === 'admin' ? finish() : router.replace({ name: 'portal' }))
  },
  { immediate: true },
)
</script>

<template>
  <div class="wb-root flex h-full items-center justify-center gap-3 bg-wb-canvas p-6 font-wb">
    <UiSpinner />
    <p class="wb-body" role="status">Connecting to OpenRouter…</p>
  </div>
</template>
