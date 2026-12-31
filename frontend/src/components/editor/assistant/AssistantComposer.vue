<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { Send, Square } from 'lucide-vue-next'
import { ASSISTANT_MESSAGE_MAX } from '@/services/assistantService'
import { useTouchInput } from '@/composables/useViewport'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'

/** Input of the assistant column. Enter sends, except on touch keyboards. */
const text = defineModel<string>({ required: true })

defineProps<{ sending: boolean; canSend: boolean }>()
const emit = defineEmits<{ send: []; stop: [] }>()

const touch = useTouchInput()
const root = ref<HTMLElement | null>(null)
const hint = computed(() => (touch.value ? '' : 'Enter sends, Shift+Enter starts a new line.'))

function onKeydown(event: KeyboardEvent): void {
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return
  if (touch.value && !event.ctrlKey && !event.metaKey) return
  event.preventDefault()
  emit('send')
}

async function focus(): Promise<void> {
  await nextTick()
  root.value?.querySelector('textarea')?.focus()
}

defineExpose({ focus })
</script>

<template>
  <div ref="root" class="space-y-2 border-t border-wb-line p-3">
    <slot />
    <UiField label="Your message" :hint="hint">
      <UiTextarea
        v-model="text"
        class="max-sm:!text-base"
        :rows="2"
        :max-rows="6"
        :maxlength="ASSISTANT_MESSAGE_MAX"
        placeholder="Ask a question or describe a change"
        @keydown="onKeydown"
      />
    </UiField>
    <!-- One row on phones, where the keyboard leaves little room. -->
    <div class="flex items-center gap-2 sm:block sm:space-y-2">
      <div class="min-w-0 flex-1"><slot name="suggestions" /></div>
      <div class="flex shrink-0 justify-end">
        <UiButton v-if="sending" class="max-sm:h-10" :icon="Square" @click="emit('stop')">Stop</UiButton>
        <UiButton v-else class="max-sm:h-10" variant="ai" :icon="Send" :disabled="!canSend" @click="emit('send')">Send</UiButton>
      </div>
    </div>
  </div>
</template>
