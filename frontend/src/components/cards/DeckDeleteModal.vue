<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Trash2 } from 'lucide-vue-next'
import type { UserDeckRecord } from '@/types/cards'
import { cardsService } from '@/services/cardsService'
import { useToast } from '@/composables/useToast'
import UiButton from '@/components/ui/UiButton.vue'
import UiCheckbox from '@/components/ui/UiCheckbox.vue'
import UiModal from '@/components/ui/UiModal.vue'

/** Deletes a deck and, if the player wants, the installed cards only this deck uses. */
const open = defineModel<boolean>('open', { required: true })
const props = defineProps<{ deck: UserDeckRecord }>()
const emit = defineEmits<{ deleted: [deckId: string] }>()

const MAX_NAMES = 12
const toast = useToast()
const unused = ref<{ id: string; name: string }[]>([])
const removeCards = ref(false)
const deleting = ref(false)

const label = computed(() => {
  const count = unused.value.length
  return count === 1 ? 'Also delete the card only this deck uses' : `Also delete ${count} cards only this deck uses`
})
const names = computed(() => {
  const shown = unused.value.slice(0, MAX_NAMES).map((card) => card.name)
  const more = unused.value.length - shown.length
  return more > 0 ? `${shown.join(', ')} and ${more} more` : shown.join(', ')
})

watch(open, async (isOpen) => {
  if (!isOpen) return
  unused.value = []
  removeCards.value = false
  try {
    unused.value = await cardsService.unusedDeckCards(props.deck.id)
  } catch {
    // Without the list the deck can still be deleted; the cards stay.
  }
})

async function remove(): Promise<void> {
  deleting.value = true
  try {
    await cardsService.deleteDeck(props.deck.id, removeCards.value)
    open.value = false
    toast.success('Deck deleted.')
    emit('deleted', props.deck.id)
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'Failed to delete deck.')
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <UiModal v-model:open="open" title="Delete deck" size="sm" :persistent="deleting">
    <div class="space-y-4">
      <p class="wb-body">
        Delete "{{ deck.name }}"? Characters using it as their favourite deck will be cleared.
      </p>
      <UiCheckbox
        v-if="unused.length > 0"
        v-model="removeCards"
        :label="label"
        :description="names"
        :disabled="deleting"
      />
    </div>
    <template #footer>
      <UiButton variant="ghost" :disabled="deleting" @click="open = false">Cancel</UiButton>
      <UiButton variant="danger" :icon="Trash2" :loading="deleting" @click="remove">Delete</UiButton>
    </template>
  </UiModal>
</template>
