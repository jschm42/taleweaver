<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '@/composables/useApi'
import { consumeOidcCode } from '@/composables/useOidcExchange'
import { authState } from '@/store/auth'

const route = useRoute()
const router = useRouter()
const loading = ref(true)
const error = ref('')
const pending = ref<any>(null)

function consentPath(requestId: string): string {
  return `/oauth/consent?request_id=${encodeURIComponent(requestId)}`
}

onMounted(async () => {
  const requestId = typeof route.query.request_id === 'string' ? route.query.request_id : ''
  if (!requestId) {
    error.value = 'Missing authorization request.'
    loading.value = false
    return
  }
  try {
    await consumeOidcCode(route.query)
  } catch (e) {
    console.error('OIDC exchange failed:', e)
    error.value = 'Single sign-on failed. Please try again.'
    loading.value = false
    return
  }
  if (!authState.token) {
    await router.replace({ name: 'login', query: { redirect: consentPath(requestId) } })
    return
  }
  try {
    pending.value = await api.getOAuthPending(requestId)
  } catch (e: any) {
    if (e?.status === 401) {
      await router.replace({ name: 'login', query: { redirect: consentPath(requestId) } })
      return
    }
    error.value = e?.message || 'Authorization request not found or expired.'
  } finally {
    loading.value = false
  }
})

async function decide(approve: boolean) {
  if (!pending.value) return
  loading.value = true
  error.value = ''
  try {
    const res = await api.decideOAuthPending({
      request_id: pending.value.request_id,
      csrf_token: pending.value.csrf_token,
      approve,
    })
    if (res.redirect_to) window.location.href = res.redirect_to
  } catch (e: any) {
    error.value = e?.message || 'Failed to complete authorization.'
    loading.value = false
  }
}
</script>

<template>
  <div class="min-h-screen flex items-center justify-center bg-[#02060c] p-6">
    <div class="w-full max-w-lg bg-black/50 border border-white/10 rounded-2xl p-8 text-white">
      <h1 class="text-2xl font-black mb-2">Authorize Application</h1>
      <p class="text-slate-400 text-sm mb-6">An application is requesting access to your TaleWeaver account.</p>

      <div v-if="loading" class="text-slate-400">Loading...</div>
      <div v-else-if="error" class="text-red-400 text-sm">{{ error }}</div>
      <div v-else-if="pending" class="space-y-4">
        <div class="rounded-xl border border-white/10 p-4 bg-white/5">
          <div class="text-xs uppercase tracking-widest text-slate-500 mb-1">Client</div>
          <div class="font-bold">{{ pending.client_name }}</div>
          <div class="text-xs text-slate-400 break-all">{{ pending.client_id }}</div>
        </div>
        <div class="rounded-xl border border-white/10 p-4 bg-white/5">
          <div class="text-xs uppercase tracking-widest text-slate-500 mb-1">Redirect Host</div>
          <div class="font-mono text-sm">{{ pending.redirect_host }}</div>
        </div>
        <div class="rounded-xl border border-white/10 p-4 bg-white/5">
          <div class="text-xs uppercase tracking-widest text-slate-500 mb-1">Requested Scopes</div>
          <div class="flex flex-wrap gap-2">
            <span v-for="s in pending.scopes" :key="s" class="px-2 py-1 rounded bg-white/10 text-xs font-mono">{{ s }}</span>
          </div>
        </div>
        <div class="flex gap-3 pt-2">
          <button class="flex-1 py-3 rounded-xl bg-aether-primary/20 text-aether-primary font-bold border border-aether-primary/30" @click="decide(true)">Allow</button>
          <button class="flex-1 py-3 rounded-xl bg-white/5 text-slate-300 font-bold border border-white/10" @click="decide(false)">Deny</button>
        </div>
      </div>
    </div>
  </div>
</template>
