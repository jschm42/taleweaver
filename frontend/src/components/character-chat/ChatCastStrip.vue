<script setup lang="ts">
import type { CharacterChatMember } from '@/types/characterChat'
import { getImageUrl } from '@/utils/game_icons'
import { characterInitials } from '@/utils/characterInitials'

const props = defineProps<{
  members: CharacterChatMember[]
  phone: boolean
}>()

function portrait(url: string | null): string {
  return url ? getImageUrl(url) || url : ''
}
</script>

<template>
  <aside
    :class="
      props.phone
        ? 'tw-chat-panel flex shrink-0 gap-2 overflow-x-auto border-b px-3 py-2'
        : 'tw-chat-panel flex w-64 shrink-0 flex-col gap-2 overflow-y-auto border-r p-3'
    "
    aria-label="Cast"
  >
    <div
      v-if="!props.phone"
      class="px-1 text-xs font-semibold uppercase tracking-wider opacity-70"
    >
      Cast ({{ props.members.length }})
    </div>

    <div
      v-for="member in props.members"
      :key="member.key"
      :class="
        props.phone
          ? 'tw-chat-card flex shrink-0 items-center gap-2 rounded-lg border px-2.5 py-1.5'
          : 'tw-chat-card flex items-center gap-3 rounded-xl border p-2.5'
      "
    >
      <img
        v-if="portrait(member.profile_image)"
        :src="portrait(member.profile_image)"
        :alt="member.name"
        :class="
          props.phone
            ? 'h-8 w-8 shrink-0 rounded-full object-cover object-top'
            : 'h-11 w-11 shrink-0 rounded-full object-cover object-top'
        "
      />
      <span
        v-else
        :class="
          props.phone
            ? 'tw-chat-initials flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-bold'
            : 'tw-chat-initials flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-sm font-bold'
        "
      >
        {{ characterInitials(member.name) }}
      </span>

      <div class="min-w-0">
        <div class="truncate text-sm font-semibold leading-tight">
          {{ member.name }}
        </div>
        <div v-if="member.deleted" class="text-[11px] opacity-65">
          Removed from library
        </div>
      </div>
    </div>
  </aside>
</template>
