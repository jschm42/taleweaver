<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Check } from 'lucide-vue-next'
import type { LibraryCharacter } from '@/types/heroes'
import type { CharacterChat } from '@/types/characterChat'
import { useToast } from '@/composables/useToast'
import { getImageUrl } from '@/utils/game_icons'
import { characterInitials } from '@/utils/characterInitials'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiSelect from '@/components/ui/UiSelect.vue'

const open = defineModel<boolean>('open', { default: false })

const props = defineProps<{
  chat: CharacterChat
  characters: LibraryCharacter[]
  saving: boolean
}>()

const emit = defineEmits<{
  save: [payload: { character_ids: string[]; player_character_id: string | null }]
}>()

const toast = useToast()
const selectedIds = ref<string[]>([])
const playerCharacterId = ref<string>('')

watch(open, (isOpen) => {
  if (!isOpen) return
  selectedIds.value = props.chat.members
    .map((m) => m.character_id)
    .filter((id) => props.characters.some((c) => c.id === id))
  playerCharacterId.value = props.chat.player_character_id || ''
})

const canSave = computed(
  () => selectedIds.value.length >= 1 && selectedIds.value.length <= 5 && !props.saving,
)

const speakAsOptions = computed(() => [
  { value: '', label: 'Yourself (Gamer)' },
  ...props.characters.map((c) => ({
    value: c.id,
    label: c.sheet.name || 'Unnamed',
  })),
])

function toggleCharacter(id: string): void {
  if (selectedIds.value.includes(id)) {
    selectedIds.value = selectedIds.value.filter((item) => item !== id)
    return
  }
  if (selectedIds.value.length >= 5) {
    toast.info('Pick at most 5 characters.')
    return
  }
  selectedIds.value = [...selectedIds.value, id]
}

function portraitUrl(char: LibraryCharacter): string {
  const raw = char.sheet.profile_image
  return raw ? getImageUrl(raw) || raw : ''
}

function submit(): void {
  if (!canSave.value) return
  emit('save', {
    character_ids: selectedIds.value,
    player_character_id: playerCharacterId.value || null,
  })
}
</script>

<template>
  <UiModal
    v-model:open="open"
    title="Cast & persona"
    description="Change who is in this chat (1 to 5 characters) or who you speak as."
    size="lg"
    :persistent="props.saving"
    above-fullscreen
  >
    <div class="space-y-5">
      <UiField
        label="Cast"
        :hint="`${selectedIds.length} of 5 selected. Earlier messages stay intact.`"
      >
        <div class="grid max-h-56 grid-cols-1 gap-2 overflow-y-auto pr-1 sm:grid-cols-2">
          <button
            v-for="char in props.characters"
            :key="char.id"
            type="button"
            class="flex items-center gap-3 rounded-lg border px-3 py-2 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
            :class="
              selectedIds.includes(char.id)
                ? 'border-wb-accent bg-wb-accent/10 text-wb-strong'
                : 'border-wb-line bg-wb-surface text-wb-ink hover:border-wb-line-strong'
            "
            @click="toggleCharacter(char.id)"
          >
            <img
              v-if="portraitUrl(char)"
              :src="portraitUrl(char)"
              alt=""
              class="h-10 w-10 shrink-0 rounded-full object-cover object-top"
            />
            <span
              v-else
              class="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-wb-raised text-xs font-semibold text-wb-muted"
            >
              {{ characterInitials(char.sheet.name || 'Character') }}
            </span>
            <span class="min-w-0 flex-1">
              <span class="wb-body block truncate font-medium">{{ char.sheet.name || 'Unnamed' }}</span>
              <span class="wb-hint block truncate">{{ char.sheet.role || 'Character' }}</span>
            </span>
            <Check v-if="selectedIds.includes(char.id)" class="h-4 w-4 shrink-0 text-wb-accent" />
          </button>
        </div>
      </UiField>

      <UiField
        label="Speak as"
        hint="Speak as yourself (Gamer) or as one of your own characters."
      >
        <UiSelect v-model="playerCharacterId" :options="speakAsOptions" />
      </UiField>
    </div>

    <template #footer>
      <div class="flex justify-end gap-2">
        <UiButton :disabled="props.saving" @click="open = false">Cancel</UiButton>
        <UiButton
          variant="primary"
          :disabled="!canSave"
          :loading="props.saving"
          @click="submit"
        >
          Save
        </UiButton>
      </div>
    </template>
  </UiModal>
</template>
