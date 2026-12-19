<script setup lang="ts">
import { Trash2 } from 'lucide-vue-next'
import { getImageUrl } from '@/utils/game_icons'
import UiIconButton from '@/components/ui/UiIconButton.vue'

export interface ArtChoice {
  id: string
  url: string
  label: string
  removable?: boolean
}

/** 2:3 images to pick one from; drafts can be deleted. */
defineProps<{ choices: ArtChoice[]; selected: string | null; disabled?: boolean }>()
const emit = defineEmits<{ select: [id: string]; remove: [id: string] }>()
</script>

<template>
  <ul class="grid grid-cols-3 sm:grid-cols-5 gap-3">
    <li v-for="choice in choices" :key="choice.id" class="space-y-1">
      <button
        type="button"
        class="block w-full overflow-hidden rounded-md border-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
        :class="selected === choice.id ? 'border-wb-accent' : 'border-wb-line hover:border-wb-line-strong'"
        :aria-pressed="selected === choice.id"
        :aria-label="`Use ${choice.label}`"
        :disabled="disabled"
        @click="emit('select', choice.id)"
      >
        <img :src="getImageUrl(choice.url)" alt="" loading="lazy" class="aspect-[2/3] w-full object-cover" />
      </button>
      <div class="flex h-8 items-center justify-between gap-1">
        <span class="wb-hint truncate">{{ choice.label }}</span>
        <UiIconButton
          v-if="choice.removable"
          :icon="Trash2"
          :label="`Delete ${choice.label}`"
          size="sm"
          :disabled="disabled"
          @click="emit('remove', choice.id)"
        />
      </div>
    </li>
  </ul>
</template>
