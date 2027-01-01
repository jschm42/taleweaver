<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Check, MessageSquarePlus } from 'lucide-vue-next'
import type { LibraryCharacter } from '@/types/heroes'
import type { CharacterChat } from '@/types/characterChat'
import { SKINS, type SkinId } from '@/skins/skinRegistry'
import { characterChatService } from '@/services/characterChatService'
import { useToast } from '@/composables/useToast'
import { getImageUrl } from '@/utils/game_icons'
import { characterInitials, getSavedChatSkin, saveChatSkin } from '@/utils/characterInitials'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiModal from '@/components/ui/UiModal.vue'

const open = defineModel<boolean>('open', { default: false })

const props = withDefaults(
  defineProps<{
    characters: LibraryCharacter[]
    preselectedCharacterId?: string | null
  }>(),
  { preselectedCharacterId: null },
)

const emit = defineEmits<{ created: [chat: CharacterChat] }>()

const toast = useToast()
const selectedIds = ref<string[]>([])
const selectedSkin = ref<SkinId>(getSavedChatSkin())
const situation = ref('')
const title = ref('')
const creating = ref(false)

watch(
  () => [open.value, props.preselectedCharacterId] as const,
  ([isOpen, preId]) => {
    if (!isOpen) return
    selectedIds.value = preId && props.characters.some((c) => c.id === preId) ? [preId] : []
    selectedSkin.value = getSavedChatSkin()
    situation.value = ''
    title.value = ''
  },
)

const canSubmit = computed(
  () => selectedIds.value.length >= 1 && selectedIds.value.length <= 5 && !creating.value,
)

function toggleCharacter(id: string): void {
  const idx = selectedIds.value.indexOf(id)
  if (idx >= 0) {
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

async function submit(): Promise<void> {
  if (!canSubmit.value) return
  creating.value = true
  try {
    const chat = await characterChatService.create({
      character_ids: selectedIds.value,
      ui_skin: selectedSkin.value,
      situation: situation.value.trim(),
      title: title.value.trim() || undefined,
    })
    saveChatSkin(selectedSkin.value)
    open.value = false
    emit('created', chat)
  } catch (err) {
    toast.error(err instanceof Error ? err.message : 'Failed to create chat.')
  } finally {
    creating.value = false
  }
}
</script>

<template>
  <UiModal
    v-model:open="open"
    title="New character chat"
    description="Pick 1 to 5 characters from your library and a dialog skin."
    size="lg"
    :persistent="creating"
  >
    <div class="space-y-5">
      <UiField
        label="Cast"
        :hint="`${selectedIds.length} of 5 selected`"
      >
        <div class="grid max-h-56 grid-cols-1 gap-2 overflow-y-auto pr-1 sm:grid-cols-2">
          <button
            v-for="char in props.characters"
            :key="char.id"
            type="button"
            class="flex items-center gap-3 rounded-xl border px-3 py-2 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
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

      <UiField label="Situation (optional)" hint="One-line setting or mood for the conversation.">
        <UiInput v-model="situation" placeholder="e.g. By the campfire at night" maxlength="500" />
      </UiField>

      <UiField label="Title (optional)" hint="Defaults to the cast's names.">
        <UiInput v-model="title" placeholder="Leave blank for cast names" maxlength="200" />
      </UiField>

      <UiField label="Dialog skin">
        <div class="grid grid-cols-2 gap-2 sm:grid-cols-3">
          <button
            v-for="skin in SKINS"
            :key="skin.id"
            type="button"
            class="flex items-center gap-2 rounded-md border px-2.5 py-2 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
            :class="
              selectedSkin === skin.id
                ? 'border-wb-accent bg-wb-accent/10 text-wb-strong'
                : 'border-wb-line bg-wb-surface text-wb-ink hover:border-wb-line-strong'
            "
            @click="selectedSkin = skin.id"
          >
            <span class="flex shrink-0 overflow-hidden rounded-md">
              <span class="h-4 w-2" :style="{ backgroundColor: skin.swatch[0] }" />
              <span class="h-4 w-2" :style="{ backgroundColor: skin.swatch[1] }" />
              <span class="h-4 w-2" :style="{ backgroundColor: skin.swatch[2] }" />
            </span>
            <span class="wb-label truncate">{{ skin.label }}</span>
          </button>
        </div>
      </UiField>
    </div>

    <template #footer>
      <div class="flex justify-end gap-2">
        <UiButton :disabled="creating" @click="open = false">Cancel</UiButton>
        <UiButton
          variant="primary"
          :icon="MessageSquarePlus"
          :disabled="!canSubmit"
          :loading="creating"
          @click="submit"
        >
          Start chat
        </UiButton>
      </div>
    </template>
  </UiModal>
</template>
