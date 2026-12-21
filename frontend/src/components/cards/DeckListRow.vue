<script setup lang="ts">
import { computed } from 'vue'
import { Minus, Pencil, Plus } from 'lucide-vue-next'
import type { CardCatalogItem } from '@/types/cards'
import UiIconButton from '@/components/ui/UiIconButton.vue'

/** One card of a deck with its count. */
const props = defineProps<{
  cardId: string
  count: number
  item: CardCatalogItem | null
  /** The deck cannot be changed; only a personal picture is possible. */
  locked: boolean
  busy: boolean
}>()

const emit = defineEmits<{ edit: [item: CardCatalogItem]; add: []; remove: [] }>()

const editable = computed(() => Boolean(props.item && (!props.locked || props.item.art_editable)))
const editLabel = computed(() => (props.item?.locked && props.item.art_editable ? 'Change picture' : 'Edit card'))
</script>

<template>
  <div class="flex items-center justify-between gap-2 rounded-md border border-wb-line bg-wb-surface px-2.5 py-1.5">
    <div class="flex items-center gap-2.5 min-w-0">
      <img
        v-if="item?.definition.image_url"
        :src="item.definition.image_url"
        :alt="item.definition.name"
        class="w-8 h-11 rounded-md object-cover border border-wb-line shrink-0"
      />
      <div class="min-w-0">
        <div class="wb-label text-wb-text truncate">{{ item?.definition.name || cardId }}</div>
        <div class="wb-hint text-wb-muted">
          {{ item?.definition.cost ?? '?' }} Ember &middot;
          {{ item?.definition.kind.toLowerCase() || 'card' }}
        </div>
      </div>
    </div>
    <div class="flex items-center gap-1 shrink-0">
      <UiIconButton
        v-if="item && editable"
        :icon="Pencil"
        :label="editLabel"
        size="sm"
        :disabled="busy"
        @click="emit('edit', item)"
      />
      <UiIconButton v-if="!locked" :icon="Minus" label="Remove copy" size="sm" @click="emit('remove')" />
      <span class="wb-label text-wb-text w-5 text-center">{{ count }}</span>
      <UiIconButton v-if="!locked" :icon="Plus" label="Add copy" size="sm" @click="emit('add')" />
    </div>
  </div>
</template>
