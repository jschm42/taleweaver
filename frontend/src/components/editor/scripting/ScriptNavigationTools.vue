<script setup lang="ts">
/** Toolbar buttons "Outline" and "Insert ID" of the script editor, with the id dialog. */
import { computed, inject, ref } from 'vue'
import { Hash, ListTree } from 'lucide-vue-next'
import EntityIdModal from '@/components/editor/scripting/EntityIdModal.vue'
import { SCRIPT_ENTITIES } from '@/components/editor/scripting/scriptEntities'
import UiButton from '@/components/ui/UiButton.vue'

const outlineOpen = defineModel<boolean>('outlineOpen', { required: true })
const props = defineProps<{ functionCount: number; disabled: boolean }>()
const emit = defineEmits<{ 'insert-id': [id: string] }>()

const provided = inject(SCRIPT_ENTITIES, null)
const entities = computed(() => provided?.value ?? [])
const pickerOpen = ref(false)

function openPicker(): void {
  if (!props.disabled && entities.value.length) pickerOpen.value = true
}

defineExpose({ openPicker })
</script>

<template>
  <UiButton
    v-if="functionCount || outlineOpen"
    size="sm"
    :icon="ListTree"
    :aria-pressed="outlineOpen"
    @click="outlineOpen = !outlineOpen"
  >
    Outline ({{ functionCount }})
  </UiButton>
  <UiButton v-if="entities.length" size="sm" :icon="Hash" :disabled="disabled" title="Insert an ID (Ctrl+I)" @click="openPicker">
    Insert ID
  </UiButton>
  <EntityIdModal v-model:open="pickerOpen" :entities="entities" @select="(id) => emit('insert-id', id)" />
</template>
