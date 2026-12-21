<script setup lang="ts">
import { Copy } from 'lucide-vue-next'
import type { CardCatalogItem } from '@/types/cards'
import UiButton from '@/components/ui/UiButton.vue'
import UiNotice from '@/components/ui/UiNotice.vue'

/** Shown for cards that are changed in a copy only. */
defineProps<{ item: CardCatalogItem; copyable: boolean; disabled: boolean }>()

const emit = defineEmits<{ copy: [] }>()
</script>

<template>
  <UiNotice tone="info" title="This card is an original">
    <template v-if="item.art_editable">
      It came without artwork, so you can give it a picture of your own. Only you see it, and it is not exported.
      To change text, values or abilities, make a copy.
    </template>
    <template v-else>Everyone who has it gets the same card. To change it, make a copy.</template>
    <template v-if="copyable" #action>
      <UiButton variant="secondary" size="sm" :icon="Copy" :disabled="disabled" @click="emit('copy')">
        Make an own copy
      </UiButton>
    </template>
  </UiNotice>
</template>
