<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Check, Sparkles, Trash2, Undo2 } from 'lucide-vue-next'
import type { AssistantProposal } from '@/services/assistantService'
import type { AppliedChange } from '@/composables/editor/assistant/assistantConversation'
import { blockedChanges, patchChanges, selectedProposal } from '@/composables/editor/assistant/assistantProposals'
import AssistantPatchChanges from '@/components/editor/assistant/AssistantPatchChanges.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDisclosure from '@/components/ui/UiDisclosure.vue'
import UiNotice from '@/components/ui/UiNotice.vue'

/** One change proposal: before and after per field, applied as a whole or in part, undone with one click. */
const props = defineProps<{
  proposal: AssistantProposal
  /** Set once the proposal was applied. */
  applied?: AppliedChange
  busy: boolean
  disabled: boolean
}>()

const emit = defineEmits<{ apply: [selection: AssistantProposal]; undo: []; fix: [findings: string[]] }>()

const excluded = ref<ReadonlySet<string>>(new Set())
// After applying, the card holds only the selected part.
watch(() => props.proposal, () => (excluded.value = new Set()))
const changes = computed(() => patchChanges(props.proposal))
const isDeletion = computed(() => changes.value.some((change) => change.isDeletion))
const count = computed(() => changes.value.reduce((sum, change) => sum + (change.isNew ? 1 : change.fields.length), 0))
const blocked = computed(() => blockedChanges(changes.value, excluded.value))
const selection = computed(() => selectedProposal(props.proposal, excluded.value))

function toggle(key: string): void {
  const next = new Set(excluded.value)
  if (!next.delete(key)) next.add(key)
  excluded.value = next
}
</script>

<template>
  <article class="space-y-3 rounded-xl border border-wb-line-strong bg-wb-raised p-3">
    <header class="flex items-start justify-between gap-2">
      <h3 class="wb-subheading min-w-0 break-words">{{ proposal.title }}</h3>
      <UiBadge v-if="applied" tone="accent">Applied</UiBadge>
    </header>
    <p class="wb-body text-wb-body">{{ proposal.summary }}</p>

    <template v-if="applied">
      <UiDisclosure label="Show the changes">
        <AssistantPatchChanges v-for="change in changes" :key="change.key" :change="change" :excluded="new Set()" :selectable="false" />
      </UiDisclosure>
      <UiNotice v-if="applied.findings.length" tone="warn" title="New validation findings">
        <ul class="space-y-1">
          <li v-for="finding in applied.findings" :key="finding" class="break-words">{{ finding }}</li>
        </ul>
        <UiButton class="mt-2 max-sm:h-10" size="sm" variant="ai" :icon="Sparkles" :disabled="disabled" @click="emit('fix', applied.findings)">Suggest a fix</UiButton>
      </UiNotice>
      <UiButton v-if="applied.id" class="max-sm:h-10" size="sm" :icon="Undo2" :loading="busy" :disabled="disabled" @click="emit('undo')">Undo</UiButton>
    </template>
    <template v-else>
      <AssistantPatchChanges
        v-for="change in changes"
        :key="change.key"
        :change="change"
        :excluded="excluded"
        :selectable="count > 1"
        :blocked="blocked.has(change.key)"
        @toggle="toggle"
      />
      <UiButton
        class="max-sm:h-10"
        size="sm"
        :variant="isDeletion ? 'danger' : 'primary'"
        :icon="isDeletion ? Trash2 : Check"
        :loading="busy"
        :disabled="disabled || !selection.patches.length"
        @click="emit('apply', selection)"
      >
        {{ isDeletion ? 'Delete…' : excluded.size ? 'Apply selection' : 'Apply' }}
      </UiButton>
    </template>
  </article>
</template>
