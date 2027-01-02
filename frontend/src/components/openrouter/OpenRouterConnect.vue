<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ExternalLink, KeyRound, Plug } from 'lucide-vue-next'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import { OPENROUTER_CREDITS_URL } from '@/services/openRouterService'
import {
  cancelManualConnect, completeManualConnect, connectOpenRouter, isOpenRouterConnected, isOpenRouterFromEnvironment,
  openRouterCallbackUrl, openRouterState, prepareManualConnect, refreshOpenRouterCredits,
} from '@/store/openRouter'
import type { ConnectOrigin } from '@/utils/openRouterConnect'

/** Sign in at OpenRouter instead of copying an API key; with a pasted code where it cannot return here. */
const props = defineProps<{ origin: ConnectOrigin }>()

const code = ref('')
const canReturn = computed((): boolean => openRouterCallbackUrl() !== null)
const linkClass =
  'inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-wb-accent px-4 wb-body font-medium text-white ' +
  'hover:bg-wb-accent/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent'

async function submitCode(): Promise<void> {
  if (!code.value.trim()) return
  if (await completeManualConnect(code.value)) code.value = ''
}

onMounted(refreshOpenRouterCredits)
</script>

<template>
  <div class="space-y-3">
    <form v-if="openRouterState.manual" class="space-y-4" @submit.prevent="submitCode">
      <ol class="list-decimal space-y-1 pl-5 wb-body">
        <li>Open OpenRouter, sign in or create an account, and approve TaleWeaver.</li>
        <li>Copy the code it shows. It works once, for 10 minutes.</li>
        <li>Come back to this page and paste it below.</li>
      </ol>
      <a :href="openRouterState.manual.authUrl" target="_blank" rel="noopener noreferrer" :class="linkClass">
        Open OpenRouter
        <ExternalLink class="h-4 w-4" aria-hidden="true" />
      </a>
      <UiField label="Code from OpenRouter">
        <UiInput v-model="code" autocomplete="off" autocapitalize="off" spellcheck="false" mono class="max-sm:!h-11 max-sm:!text-base" />
      </UiField>
      <div class="flex flex-wrap gap-2">
        <UiButton variant="primary" type="submit" class="min-h-10" :loading="openRouterState.isWorking" :disabled="!code.trim()">
          Connect
        </UiButton>
        <UiButton variant="ghost" class="min-h-10" @click="cancelManualConnect">Cancel</UiButton>
      </div>
    </form>

    <template v-else-if="isOpenRouterConnected">
      <UiNotice tone="success" title="Connected to OpenRouter">
        {{ isOpenRouterFromEnvironment ? 'The key comes from the server environment.' : 'The key is stored encrypted on your server.' }}
        <template v-if="!isOpenRouterFromEnvironment" #action>
          <div class="flex flex-wrap items-center gap-2">
            <UiButton size="sm" class="max-sm:min-h-10" :loading="openRouterState.isWorking" @click="connectOpenRouter(props.origin)">
              Connect again
            </UiButton>
            <UiButton v-if="canReturn" size="sm" variant="ghost" class="max-sm:min-h-10" :disabled="openRouterState.isWorking" @click="prepareManualConnect">
              Use a code instead
            </UiButton>
          </div>
        </template>
      </UiNotice>
      <UiNotice v-if="openRouterState.needsCredits" tone="warn" title="Add credits before you play">
        This OpenRouter account has not bought credits yet. The suggested models need them; a small amount is enough to start.
        <template #action>
          <div class="flex flex-wrap items-center gap-2">
            <a :href="OPENROUTER_CREDITS_URL" target="_blank" rel="noopener noreferrer" :class="linkClass">
              Add credits
              <ExternalLink class="h-4 w-4" aria-hidden="true" />
            </a>
            <UiButton variant="ghost" class="min-h-10" @click="refreshOpenRouterCredits">Check again</UiButton>
          </div>
        </template>
      </UiNotice>
    </template>

    <div v-else class="space-y-2">
      <div class="flex flex-wrap gap-2">
        <UiButton variant="primary" :icon="Plug" class="min-h-11 max-sm:w-full" :loading="openRouterState.isWorking" @click="connectOpenRouter(props.origin)">
          Connect with OpenRouter
        </UiButton>
        <UiButton v-if="canReturn" :icon="KeyRound" class="min-h-11 max-sm:w-full" :disabled="openRouterState.isWorking" @click="prepareManualConnect">
          Use a code instead
        </UiButton>
      </div>
      <p class="wb-body text-wb-body">
        {{ canReturn
          ? 'If OpenRouter shows an error or does not come back here, use a code instead.'
          : 'OpenRouter cannot return to this address. It shows you a code, and you paste it here in the next step.' }}
      </p>
    </div>

    <UiNotice v-if="openRouterState.error" tone="danger">{{ openRouterState.error }}</UiNotice>
  </div>
</template>
