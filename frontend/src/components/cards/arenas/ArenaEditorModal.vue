<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import type { ArenaWritePayload, DuelArena } from '@/types/cardArenas'
import { useCardArtDrafts } from '@/composables/useCardArtDrafts'
import { useConfirm } from '@/composables/useDialogs'
import { useToast } from '@/composables/useToast'
import { cardArenasService } from '@/services/cardArenasService'
import DuelArenaStylePicker from '@/components/portal/cards/lobby/DuelArenaStylePicker.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiModal from '@/components/ui/UiModal.vue'
import ArenaImageField from './ArenaImageField.vue'
import ArenaMusicField from './ArenaMusicField.vue'

/** Creates or changes an own arena: name, design, background image and music. */
const open = defineModel<boolean>('open', { required: true })
const props = defineProps<{ arena: DuelArena | null }>()
const emit = defineEmits<{ saved: [arena: DuelArena] }>()

type ArenaForm = Omit<ArenaWritePayload, 'image_draft_url'>

const MAX_NAME = 80

const toast = useToast()
const confirm = useConfirm()
const art = useCardArtDrafts()

function formOf(arena: DuelArena | null): ArenaForm {
  return {
    name: arena?.name ?? '',
    style: arena?.style ?? 'classic',
    music: arena?.music ? { kind: arena.music.kind, id: arena.music.id } : null,
    image_prompt: arena?.image_prompt ?? '',
    remove_image: false,
  }
}

const form = reactive<ArenaForm>(formOf(null))
const baseline = ref('')
const nameError = ref<string | null>(null)
const saving = ref(false)
const imageBusy = ref(false)
const musicBusy = ref(false)

const busy = computed(() => saving.value || imageBusy.value || musicBusy.value)
const dirty = computed(() => art.drafts.value.length > 0 || JSON.stringify(form) !== baseline.value)

watch(
  open,
  (isOpen) => {
    if (!isOpen) return
    Object.assign(form, formOf(props.arena))
    baseline.value = JSON.stringify(form)
    nameError.value = null
    art.reset(props.arena?.image_url ?? null)
  },
  { immediate: true },
)

async function requestClose(): Promise<void> {
  if (busy.value) return
  if (dirty.value) {
    const agreed = await confirm({
      title: 'Discard changes?',
      message: 'Your changes and generated images have not been saved.',
      confirmLabel: 'Discard',
      danger: true,
    })
    if (!agreed) return
  }
  art.reset(null)
  open.value = false
}

async function save(): Promise<void> {
  if (busy.value) return
  nameError.value = form.name.trim() ? null : 'Give the arena a name.'
  if (nameError.value) {
    toast.error(nameError.value)
    return
  }
  saving.value = true
  try {
    const payload: ArenaWritePayload = { ...form, image_draft_url: art.selected.value }
    const saved = props.arena
      ? await cardArenasService.update(props.arena.id, payload)
      : await cardArenasService.create(payload)
    art.settle(saved.image_url)
    emit('saved', saved)
    open.value = false
  } catch (err: unknown) {
    toast.error(err instanceof Error ? err.message : 'The arena could not be saved.')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <UiModal
    :open="open"
    :title="arena ? 'Edit arena' : 'New arena'"
    description="Where a duel takes place: the look of the board, its background and its music."
    size="xl"
    :persistent="busy"
    @update:open="requestClose"
  >
    <div class="space-y-6">
      <UiField label="Name" required :error="nameError">
        <UiInput v-model="form.name" :maxlength="MAX_NAME" :disabled="busy" placeholder="e.g. The drowned harbor" />
      </UiField>
      <DuelArenaStylePicker v-model="form.style" label="Design" />
      <section class="space-y-3 border-t border-wb-line pt-5">
        <h3 class="wb-subheading">Background image</h3>
        <ArenaImageField
          v-model:prompt="form.image_prompt"
          v-model:removed="form.remove_image"
          :art="art"
          :name="form.name"
          :design="form.style"
          :disabled="busy"
          @busy="imageBusy = $event"
        />
      </section>
      <section class="space-y-3 border-t border-wb-line pt-5">
        <h3 class="wb-subheading">Music</h3>
        <ArenaMusicField v-model="form.music" :disabled="busy" @busy="musicBusy = $event" />
      </section>
    </div>
    <template #footer>
      <UiButton variant="ghost" :disabled="busy" @click="requestClose">Cancel</UiButton>
      <UiButton variant="primary" :loading="saving" :disabled="busy" @click="save">
        {{ arena ? 'Save changes' : 'Create arena' }}
      </UiButton>
    </template>
  </UiModal>
</template>
