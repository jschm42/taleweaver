<script setup lang="ts">
/**
 * A scene's decorations (static details the narration mentions) with "Furnish room": the
 * World-Builder suggests decorations and usable objects, the author picks what to add.
 */
import { computed, ref } from 'vue'
import { Plus, Sparkles, X } from 'lucide-vue-next'
import { useToast } from '@/composables/useToast'
import { entityService } from '@/services/entityService'
import FurnishSceneModal from '@/components/editor/scenes/FurnishSceneModal.vue'
import { MAX_DECORATIONS, MAX_DECORATION_LENGTH, mergeDecorations } from '@/components/editor/scenes/sceneFurnishing'
import UiButton from '@/components/ui/UiButton.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'

const props = defineProps<{
  adventureId: string
  sceneId: string
  decorations: string[]
  /** Ids already used in the adventure, so new objects get a free one. */
  takenIds: string[]
}>()

const emit = defineEmits<{ (e: 'refresh'): void }>()

const toast = useToast()
const entry = ref('')
const saving = ref(false)
const furnishOpen = ref(false)
const isFull = computed(() => props.decorations.length >= MAX_DECORATIONS)

async function save(next: string[]): Promise<boolean> {
  saving.value = true
  try {
    await entityService.saveEntityText(props.adventureId, {
      target_type: 'scene',
      target_id: props.sceneId,
      decorative_objects: next,
    })
    emit('refresh')
    return true
  } catch (error: unknown) {
    toast.error(error instanceof Error ? error.message : 'Failed to save the decorations.')
    return false
  } finally {
    saving.value = false
  }
}

async function add(): Promise<void> {
  if (!entry.value.trim() || saving.value) return
  const next = mergeDecorations(props.decorations, [entry.value])
  if (next.length === props.decorations.length) {
    toast.warn('This decoration already exists.')
    return
  }
  if (await save(next)) entry.value = ''
}

function remove(index: number): void {
  void save(props.decorations.filter((_, i) => i !== index))
}
</script>

<template>
  <section class="space-y-3">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="wb-label">Decorations ({{ decorations.length }}/{{ MAX_DECORATIONS }})</p>
      <UiButton variant="ai" size="sm" :icon="Sparkles" :disabled="saving" @click="furnishOpen = true">Furnish room</UiButton>
    </div>
    <p class="wb-hint">
      The narrator mentions decorations, but the player can only use objects.
    </p>

    <ul v-if="decorations.length" class="flex flex-wrap gap-2">
      <li
        v-for="(item, index) in decorations"
        :key="item"
        class="wb-body flex items-center gap-1 rounded-md border border-wb-line bg-wb-raised pl-3"
      >
        {{ item }}
        <UiIconButton :icon="X" :label="`Remove ${item}`" size="sm" :disabled="saving" @click="remove(index)" />
      </li>
    </ul>
    <p v-else class="wb-hint">No decorations yet.</p>

    <form v-if="!isFull" class="flex items-center gap-2" @submit.prevent="add">
      <UiInput v-model="entry" :maxlength="MAX_DECORATION_LENGTH" placeholder="e.g. dusty bookshelf" aria-label="New decoration" />
      <UiButton type="submit" :icon="Plus" :disabled="!entry.trim()" :loading="saving">Add</UiButton>
    </form>

    <FurnishSceneModal
      v-model:open="furnishOpen"
      :adventure-id="adventureId"
      :scene-id="sceneId"
      :decorations="decorations"
      :taken-ids="takenIds"
      @applied="emit('refresh')"
    />
  </section>
</template>
