<script setup lang="ts">
import { Volume2 } from 'lucide-vue-next'
import type { CharacterChatMember, CharacterChatMessage } from '@/types/characterChat'
import { getImageUrl } from '@/utils/game_icons'
import { characterInitials } from '@/utils/characterInitials'

const props = withDefaults(
  defineProps<{
    message: CharacterChatMessage
    member?: CharacterChatMember | null
    streaming?: boolean
  }>(),
  { member: null, streaming: false },
)

const emit = defineEmits<{ speak: [message: CharacterChatMessage] }>()

function portrait(url: string | null | undefined): string {
  return url ? getImageUrl(url) || url : ''
}
</script>

<template>
  <div
    class="flex w-full gap-2.5"
    :class="props.message.sender === 'user' ? 'justify-end' : 'justify-start'"
  >
    <template v-if="props.message.sender === 'character'">
      <img
        v-if="portrait(props.member?.profile_image)"
        :src="portrait(props.member?.profile_image)"
        :alt="props.message.speaker_name"
        class="mt-1 h-9 w-9 shrink-0 rounded-full object-cover object-top"
      />
      <span
        v-else
        class="tw-chat-initials mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-xs font-bold"
      >
        {{ characterInitials(props.message.speaker_name) }}
      </span>
    </template>

    <div
      class="max-w-[85%] sm:max-w-[75%]"
      :class="props.message.sender === 'user' ? 'tw-chat-bubble-user' : 'tw-chat-bubble-char'"
    >
      <div class="mb-1 flex items-center justify-between gap-3 text-xs font-semibold">
        <span class="tw-chat-speaker truncate">{{ props.message.speaker_name }}</span>
        <button
          v-if="props.message.sender === 'character' && !props.streaming && props.message.text"
          type="button"
          class="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded opacity-70 transition-opacity hover:opacity-100 focus-visible:outline-none focus-visible:ring-2"
          aria-label="Read reply aloud"
          title="Read aloud"
          @click="emit('speak', props.message)"
        >
          <Volume2 class="h-3.5 w-3.5" />
        </button>
      </div>
      <div class="whitespace-pre-wrap break-words text-sm leading-relaxed sm:text-base">
        {{ props.message.text }}<span v-if="props.streaming" class="inline-block animate-pulse">▍</span>
      </div>
    </div>
  </div>
</template>
