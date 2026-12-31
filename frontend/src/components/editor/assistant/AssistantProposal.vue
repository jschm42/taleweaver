<script setup lang="ts">
import { computed } from 'vue'
import { Check } from 'lucide-vue-next'
import type { FixProposal } from '@/services/adventureService'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'

/** One change proposal inside the conversation: what changes and the button that applies it. */
const props = defineProps<{
  proposal: FixProposal
  applied: boolean
  applying: boolean
  disabled: boolean
}>()

const emit = defineEmits<{ apply: [] }>()

const TARGET_LABELS: Record<string, string> = {
  new_npc: 'New character',
  new_object: 'New item',
  npc: 'Character',
  object: 'Item',
  sequence: 'Chapter',
}

function targetLabel(type: string, id?: string | null): string {
  const label = TARGET_LABELS[type] ?? type.charAt(0).toUpperCase() + type.slice(1)
  return id ? `${label} ${id}` : label
}

const changes = computed(() =>
  props.proposal.patches.map((patch, index) => ({
    key: `${patch.target_type}-${patch.target_id ?? ''}-${index}`,
    target: targetLabel(patch.target_type, patch.target_id),
    text: patch.description || Object.keys(patch.field_updates).join(', '),
  })),
)
</script>

<template>
  <article class="rounded-xl border border-wb-line-strong bg-wb-raised p-3 space-y-3">
    <header class="flex items-start justify-between gap-2">
      <h3 class="wb-subheading min-w-0 break-words">{{ proposal.title }}</h3>
      <UiBadge v-if="applied" tone="accent">Applied</UiBadge>
    </header>
    <p class="wb-body text-wb-body">{{ proposal.summary }}</p>
    <ul class="space-y-1.5">
      <li v-for="change in changes" :key="change.key" class="wb-hint break-words">
        <span class="font-medium text-wb-strong">{{ change.target }}:</span> {{ change.text }}
      </li>
    </ul>
    <UiButton v-if="!applied" class="max-sm:h-10" variant="primary" size="sm" :icon="Check" :loading="applying" :disabled="disabled" @click="emit('apply')">
      Apply
    </UiButton>
  </article>
</template>
