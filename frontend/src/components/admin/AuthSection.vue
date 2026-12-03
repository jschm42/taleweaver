<script setup lang="ts">
import { onMounted, ref } from 'vue'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import { useDraft } from '@/composables/useDraft'
import { useToast } from '@/composables/useToast'
import { apiFetch } from '@/services/http'

interface AuthSettings {
  password_login_enabled: boolean
  oidc: {
    enabled: boolean
    issuer_url: string
    client_id: string
    scopes: string[]
    auto_discover: boolean
    pkce_s256: boolean
    disable_password_login: boolean
    auto_approve_users: boolean
    username_claim: string
    email_claim: string
    name_claim: string
    client_secret_configured: boolean
    client_secret?: string
    clear_client_secret?: boolean
  }
  mcp_oauth: {
    internal_enabled: boolean
    allow_dynamic_client_registration: boolean
    external_enabled: boolean
    external_issuer_url: string
    external_audience: string
    external_jwks_url: string
    external_client_id: string
    external_auto_provision: boolean
  }
}

const { showToast } = useToast()
const loading = ref(true)
const saving = ref(false)
const clientSecret = ref('')
const clearClientSecret = ref(false)

const draft = useDraft<AuthSettings>({
  password_login_enabled: true,
  oidc: {
    enabled: false,
    issuer_url: '',
    client_id: '',
    scopes: ['openid', 'profile', 'email'],
    auto_discover: true,
    pkce_s256: true,
    disable_password_login: false,
    auto_approve_users: false,
    username_claim: 'preferred_username',
    email_claim: 'email',
    name_claim: 'name',
    client_secret_configured: false,
  },
  mcp_oauth: {
    internal_enabled: false,
    allow_dynamic_client_registration: false,
    external_enabled: false,
    external_issuer_url: '',
    external_audience: '',
    external_jwks_url: '',
    external_client_id: '',
    external_auto_provision: false,
  },
})

async function load() {
  loading.value = true
  try {
    const res = await apiFetch('/settings/auth')
    if (!res.ok) throw new Error(await res.text())
    draft.reset(await res.json())
  } catch (err) {
    showToast(`Failed to load auth settings: ${err}`, { tone: 'error' })
  } finally {
    loading.value = false
  }
}

async function save() {
  saving.value = true
  try {
    const payload = JSON.parse(JSON.stringify(draft.current.value))
    payload.oidc.client_secret = clientSecret.value || undefined
    payload.oidc.clear_client_secret = clearClientSecret.value
    if (payload.oidc.disable_password_login) payload.password_login_enabled = false
    const res = await apiFetch('/settings/auth', { method: 'POST', includeJson: true, body: JSON.stringify(payload) })
    if (!res.ok) throw new Error(await res.text())
    draft.reset(await res.json())
    clientSecret.value = ''
    clearClientSecret.value = false
    showToast('Authentication settings saved.', { tone: 'success' })
  } catch (err) {
    showToast(`Failed to save auth settings: ${err}`, { tone: 'error' })
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="space-y-6">
    <PageHeader title="Authentication" description="Configure local login, external OIDC login, and OAuth for MCP." icon="ra ra-shield" />
    <UiNotice tone="info" title="Security">
      External OIDC login uses auto-discovery, PKCE S256, and a confidential client secret. OAuth-created users have no local password hash.
    </UiNotice>

    <UiCard :loading="loading">
      <template #header><h3 class="font-semibold">Local login</h3></template>
      <UiToggle v-model="draft.current.value.password_login_enabled" label="Enable password login form" description="Disable this when you want SSO-only access." />
    </UiCard>

    <UiCard :loading="loading">
      <template #header><h3 class="font-semibold">External OIDC login</h3></template>
      <div class="space-y-4">
        <UiToggle v-model="draft.current.value.oidc.enabled" label="Enable OIDC login" description="Allow users to sign in through an external identity provider." />
        <UiField label="Issuer URL"><UiInput v-model="draft.current.value.oidc.issuer_url" placeholder="https://keycloak.example/realms/taleweaver" /></UiField>
        <UiField label="Client ID"><UiInput v-model="draft.current.value.oidc.client_id" /></UiField>
        <UiField label="Client secret">
          <UiInput v-model="clientSecret" type="password" :placeholder="draft.current.value.oidc.client_secret_configured ? 'Configured (enter to replace)' : 'Enter client secret'" />
        </UiField>
        <UiToggle v-model="clearClientSecret" label="Clear stored client secret" />
        <UiToggle v-model="draft.current.value.oidc.auto_discover" label="Use OIDC auto-discovery" />
        <UiToggle v-model="draft.current.value.oidc.pkce_s256" label="Require PKCE S256" :disabled="true" description="Required by this implementation." />
        <UiToggle
          v-model="draft.current.value.oidc.auto_approve_users"
          label="Auto-approve new SSO users"
          description="Off by default: accounts provisioned on first SSO login stay inactive until an admin approves them."
        />
        <UiToggle v-model="draft.current.value.oidc.disable_password_login" label="Disable login form / password login" description="SSO-only mode for interactive login. Requires an admin with a linked SSO account." />
      </div>
    </UiCard>

    <UiCard :loading="loading">
      <template #header><h3 class="font-semibold">MCP OAuth</h3></template>
      <div class="space-y-4">
        <UiToggle v-model="draft.current.value.mcp_oauth.internal_enabled" label="Enable internal OAuth for MCP" description="Use TaleWeaver as OAuth authorization server for MCP clients." />
        <UiToggle v-model="draft.current.value.mcp_oauth.allow_dynamic_client_registration" label="Allow dynamic client registration" description="Allows /oauth/register for MCP clients." />
        <UiToggle v-model="draft.current.value.mcp_oauth.external_enabled" label="Enable external OAuth/OIDC tokens for MCP" description="Accept tokens issued by an external provider such as Keycloak." />
        <UiField label="External issuer URL"><UiInput v-model="draft.current.value.mcp_oauth.external_issuer_url" placeholder="https://keycloak.example/realms/taleweaver" /></UiField>
        <UiField label="External audience"><UiInput v-model="draft.current.value.mcp_oauth.external_audience" placeholder="taleweaver-mcp" /></UiField>
        <UiField label="External JWKS URL (optional)"><UiInput v-model="draft.current.value.mcp_oauth.external_jwks_url" placeholder="Auto-discovered when empty" /></UiField>
        <UiField label="External client ID (optional)">
          <UiInput v-model="draft.current.value.mcp_oauth.external_client_id" placeholder="Only accept tokens minted for this client" />
        </UiField>
        <UiToggle v-model="draft.current.value.mcp_oauth.external_auto_provision" label="Auto-provision users for external MCP tokens" description="When enabled, a verified external issuer+subject can create a passwordless local user if no linked identity exists. Keep disabled for shared IdPs unless audience and access are tightly controlled." />
      </div>
    </UiCard>

    <UiSaveBar :dirty="draft.isDirty.value || !!clientSecret || clearClientSecret" :saving="saving" @save="save" @discard="() => { draft.reset(draft.baseline.value as any); clientSecret=''; clearClientSecret=false }" />
  </div>
</template>
