<script setup lang="ts">
import { computed } from 'vue'
import DOMPurify from 'dompurify'
import { RotateCcw } from 'lucide-vue-next'
import type { AssistantProposal as Proposal } from '@/services/assistantService'
import type { AssistantMessage } from '@/composables/editor/assistant/assistantConversation'
import { renderMarkdown } from '@/utils/markdown'
import AssistantProposal from '@/components/editor/assistant/AssistantProposal.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiNotice from '@/components/ui/UiNotice.vue'

/** One message of the conversation, with its proposals. */
const props = defineProps<{
  message: AssistantMessage
  /** `<message id>:<position>` of the proposal being applied or undone. */
  busy: string | null
  canRetry: boolean
}>()

const emit = defineEmits<{ apply: [index: number, selection: Proposal]; undo: [index: number]; fix: [findings: string[]]; retry: [] }>()

// No images: an answer must not make the browser load an address the model wrote.
const html = computed(() => DOMPurify.sanitize(renderMarkdown(props.message.text).html, { FORBID_TAGS: ['img', 'style'] }))
</script>

<template>
  <div v-if="message.role === 'user'" class="ml-6 rounded-xl bg-wb-ai-soft px-3 py-2">
    <p class="wb-body whitespace-pre-wrap break-words text-wb-strong">{{ message.text }}</p>
  </div>
  <UiNotice v-else-if="message.failed" tone="danger">
    <p>{{ message.text }}</p>
    <UiButton v-if="canRetry" size="sm" class="mt-2 max-sm:h-10" :icon="RotateCcw" @click="emit('retry')">Try again</UiButton>
  </UiNotice>
  <div v-else class="space-y-3">
    <!-- eslint-disable-next-line vue/no-v-html -- sanitized above -->
    <div v-if="message.text" class="assistant-answer wb-body text-wb-body" v-html="html" />
    <AssistantProposal
      v-for="(proposal, index) in message.proposals ?? []"
      :key="index"
      :proposal="proposal"
      :applied="message.changes?.[index]"
      :busy="busy === `${message.id}:${index}`"
      :disabled="busy !== null"
      @apply="emit('apply', index, $event)"
      @undo="emit('undo', index)"
      @fix="emit('fix', $event)"
    />
  </div>
</template>

<style scoped>
.assistant-answer {
  overflow-wrap: anywhere;
}
.assistant-answer :deep(p + p),
.assistant-answer :deep(ul),
.assistant-answer :deep(ol),
.assistant-answer :deep(pre) {
  margin-top: 0.5rem;
}
.assistant-answer :deep(ul) {
  list-style: disc;
  padding-left: 1.25rem;
}
.assistant-answer :deep(ol) {
  list-style: decimal;
  padding-left: 1.25rem;
}
.assistant-answer :deep(pre) {
  overflow-x: auto;
}
</style>
