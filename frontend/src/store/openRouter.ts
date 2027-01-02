import { computed, reactive } from 'vue'
import { openRouterService } from '@/services/openRouterService'
import { settingsService } from '@/services/settingsService'
import { refreshConfig } from '@/store/config'
import { invalidateProviderModels } from '@/store/providerModels'
import { callbackUrlFor, forgetConnect, readConnect, rememberConnect, type ConnectOrigin } from '@/utils/openRouterConnect'

/** The sign-in at OpenRouter, shared by the setup assistant, the admin page and the return page. */
export const openRouterState = reactive({
  isWorking: false,
  error: '',
  needsCredits: null as boolean | null,
  /** Sign-in with a pasted code: the page to open and the token that completes it. */
  manual: null as { authUrl: string; flow: string } | null,
  /** Set after a successful sign-in, until the page that asked for it has reacted. */
  justConnected: false,
})

export const isOpenRouterConnected = computed((): boolean => Boolean(settingsService.configuredKeys.value.openrouter))
export const isOpenRouterFromEnvironment = computed(
  (): boolean => Boolean(settingsService.configuredKeys.value.openrouter?.is_env),
)

export function openRouterCallbackUrl(): string | null {
  return callbackUrlFor(window.location, import.meta.env.BASE_URL)
}

async function run(action: () => Promise<void>): Promise<boolean> {
  openRouterState.isWorking = true
  openRouterState.error = ''
  try {
    await action()
    return true
  } catch (error) {
    console.error('[OpenRouter] Connecting failed:', error)
    openRouterState.error = error instanceof Error ? error.message : 'Connecting to OpenRouter failed.'
    return false
  } finally {
    openRouterState.isWorking = false
  }
}

/** Leaves for OpenRouter, or prepares the sign-in with a pasted code when it cannot return here. */
export async function connectOpenRouter(origin: ConnectOrigin): Promise<void> {
  const callbackUrl = openRouterCallbackUrl()
  if (!callbackUrl) {
    await prepareManualConnect()
    return
  }
  await run(async () => {
    const { auth_url, flow } = await openRouterService.start(callbackUrl)
    rememberConnect({ flow, origin })
    window.location.assign(auth_url)
  })
}

export async function prepareManualConnect(): Promise<void> {
  await run(async () => {
    const { auth_url, flow } = await openRouterService.start(null)
    openRouterState.manual = { authUrl: auth_url, flow }
  })
}

export function cancelManualConnect(): void {
  openRouterState.manual = null
  openRouterState.error = ''
}

async function complete(payload: { flow: string; code: string; state?: string }): Promise<void> {
  const connection = await openRouterService.complete(payload)
  invalidateProviderModels('openrouter')
  await settingsService.fetchSettings()
  await refreshConfig()
  openRouterState.needsCredits = connection.needs_credits
  openRouterState.manual = null
  openRouterState.justConnected = true
}

export async function completeManualConnect(code: string): Promise<boolean> {
  const manual = openRouterState.manual
  if (!manual) return false
  return run(() => complete({ flow: manual.flow, code: code.trim() }))
}

/** Finishes the sign-in on the return page. The remembered sign-in works once. */
export async function completeRedirectConnect(query: { code: string; state: string }): Promise<boolean> {
  const pending = readConnect()
  forgetConnect()
  return run(async () => {
    if (!query.code) throw new Error('The sign-in at OpenRouter was cancelled.')
    if (!pending) throw new Error('This browser does not know the sign-in. Please start again.')
    await complete({ flow: pending.flow, code: query.code, state: query.state })
  })
}

export async function refreshOpenRouterCredits(): Promise<void> {
  if (!isOpenRouterConnected.value) return
  try {
    openRouterState.needsCredits = (await openRouterService.status()).needs_credits
  } catch (error) {
    // Only a hint depends on it; the connection itself is not affected.
    console.warn('[OpenRouter] The credit status is unknown:', error)
  }
}
