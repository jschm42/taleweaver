<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, toRef, watch } from 'vue'
import { MessagesSquare, Trash2, X } from 'lucide-vue-next'
import { useEditor } from '@/composables/editor/editorContext'
import type { AssistantPages } from '@/composables/editor/assistant/assistantPages'
import { useAssistantChat } from '@/composables/editor/assistant/useAssistantChat'
import { findingMessage, suggestionsFor } from '@/composables/editor/assistant/assistantSuggestions'
import { elementOf } from '@/composables/editor/assistant/editorPageInfo'
import { usePageInfo } from '@/composables/editor/assistant/usePageInfo'
import { useMediaQuery } from '@/composables/useMediaQuery'
import { useTouchInput } from '@/composables/useViewport'
import AssistantComposer from '@/components/editor/assistant/AssistantComposer.vue'
import AssistantContextSwitch from '@/components/editor/assistant/AssistantContextSwitch.vue'
import AssistantMessageItem from '@/components/editor/assistant/AssistantMessageItem.vue'
import AssistantSuggestions from '@/components/editor/assistant/AssistantSuggestions.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'

/**
 * AI assistant of the editor. From `xl` on it is a column beside the page and stays usable next to
 * open dialogs; below that it lies over the page. Spec: docs/specs/editor_assistant.md.
 */
const open = defineModel<boolean>('open', { required: true })
const props = defineProps<{ pages: AssistantPages }>()

const editor = useEditor()
// Silent: the page stays mounted and keeps what is typed into it.
const refresh = (): Promise<unknown> => Promise.all([editor.fetchAdventure({ silent: true }), editor.fetchDebugInfo()])
const chat = useAssistantChat(toRef(() => editor.adventureId), props.pages, refresh)
const { messages, input, level, conversationTokens, sending, busy, canSend } = chat

const docked = useMediaQuery('(min-width: 1280px)')
const touch = useTouchInput()
const composer = ref<InstanceType<typeof AssistantComposer> | null>(null)
const list = ref<HTMLElement | null>(null)
const page = computed(() => props.pages.current.value)
const info = usePageInfo(
  toRef(() => editor.adventureId),
  chat.pagePayload,
  () => (open.value ? [page.value.page, page.value.targetId, editor.debugData?.scenes?.length, busy.value].join(':') : null),
)
const suggestions = computed(() => suggestionsFor(
  page.value.page,
  { ...elementOf(editor, page.value), ...props.pages.unsaved() },
  info.value?.findings ?? [],
))

// Dialogs leave the docked column free (see UiModal).
watch(
  () => open.value && docked.value,
  (beside) => {
    if (beside) document.documentElement.style.setProperty('--wb-aside-width', '22rem')
    else document.documentElement.style.removeProperty('--wb-aside-width')
  },
  { immediate: true },
)
onBeforeUnmount(() => document.documentElement.style.removeProperty('--wb-aside-width'))

async function scrollToEnd(): Promise<void> {
  await nextTick()
  list.value?.scrollTo({ top: list.value.scrollHeight })
}
watch([() => messages.value.length, sending], scrollToEnd)
watch(open, (isOpen) => {
  if (!isOpen) return
  void scrollToEnd()
  if (!touch.value) void composer.value?.focus()
})

function onEscape(event: KeyboardEvent): void {
  if (docked.value) return
  event.stopPropagation()
  open.value = false
}

defineExpose({ focus: () => composer.value?.focus() })
</script>

<template>
  <aside
    v-show="open"
    aria-label="Assistant"
    data-focus-companion
    class="fixed right-0 top-0 z-[190] flex h-[var(--app-height)] w-full flex-col border-l border-wb-line bg-wb-surface font-wb shadow-wb-float sm:w-96 xl:static xl:z-auto xl:h-full xl:w-[22rem] xl:shrink-0 xl:shadow-none"
    @keydown.esc="onEscape"
  >
    <header class="flex items-center gap-1 border-b border-wb-line px-3 py-2">
      <div class="min-w-0 flex-1">
        <h2 class="wb-subheading">Assistant</h2>
        <p class="wb-hint truncate" :title="page.label">Sees: {{ page.label }}</p>
      </div>
      <UiIconButton v-if="messages.length" :icon="Trash2" label="Clear the conversation" class="max-sm:h-10 max-sm:w-10" @click="chat.clear()" />
      <UiIconButton :icon="X" label="Close the assistant" class="max-sm:h-10 max-sm:w-10" @click="open = false" />
    </header>

    <div ref="list" class="flex-1 space-y-4 overflow-y-auto px-3 py-4" aria-live="polite">
      <div v-if="!messages.length" class="space-y-2 text-wb-muted">
        <MessagesSquare class="h-5 w-5 text-wb-ai-text" aria-hidden="true" />
        <p class="wb-body">
          Ask about this adventure, for example “Which quests use this item?”, or describe a change. Proposals only take effect when you apply them.
        </p>
      </div>
      <AssistantMessageItem
        v-for="(message, index) in messages"
        :key="message.id"
        :message="message"
        :busy="busy"
        :can-retry="!sending && index === messages.length - 1 && messages[index - 1]?.role === 'user'"
        @apply="(position, selection) => chat.apply(message, position, selection)"
        @undo="chat.undo(message, $event)"
        @fix="chat.sendSuggestion(findingMessage($event))"
        @retry="chat.retry(message)"
      />
      <UiSpinner v-if="sending" size="sm" label="The assistant is thinking" />
    </div>

    <AssistantComposer ref="composer" v-model="input" :sending="sending" :can-send="canSend" @send="chat.send()" @stop="chat.stop()">
      <AssistantContextSwitch v-model="level" :estimate="info?.tokens ?? null" :conversation="conversationTokens" />
      <template #suggestions>
        <AssistantSuggestions v-if="!sending && !input" :suggestions="suggestions" @pick="chat.sendSuggestion($event.message)" />
      </template>
    </AssistantComposer>
  </aside>
</template>
