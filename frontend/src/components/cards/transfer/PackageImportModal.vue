<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { FolderOpen, Upload } from 'lucide-vue-next'
import type { ImportDecisions, ImportPlan, ImportResult } from '@/types/cardPackages'
import { cardPackageService } from '@/services/cardPackageService'
import { useToast } from '@/composables/useToast'
import {
  changesCollection,
  initialDecisions,
  MAX_PACKAGE_BYTES,
  PACKAGE_ACCEPT,
  resultText,
} from '@/utils/cardPackages'
import PackageImportPlan from '@/components/cards/transfer/PackageImportPlan.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'

/** Imports a `.cardz` or `.deckz`: pick a file, check the plan, confirm. */
const open = defineModel<boolean>('open', { required: true })
const emit = defineEmits<{ imported: [result: ImportResult] }>()

const toast = useToast()
const fileInput = ref<HTMLInputElement | null>(null)
const plan = ref<ImportPlan | null>(null)
const decisions = ref<ImportDecisions>({ cards: {}, deck: null })
const busy = ref<'read' | 'import' | null>(null)
const error = ref('')
const dragging = ref(false)

const changes = computed(() => plan.value !== null && changesCollection(plan.value, decisions.value))

watch(open, (isOpen) => {
  if (!isOpen) return
  plan.value = null
  error.value = ''
})

function message(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback
}

async function read(file: File | undefined): Promise<void> {
  dragging.value = false
  if (!file || busy.value) return
  plan.value = null
  error.value = ''
  if (file.size > MAX_PACKAGE_BYTES) {
    error.value = 'The package must be a file of at most 50 MB.'
    return
  }
  busy.value = 'read'
  try {
    const loaded = await cardPackageService.previewImport(file)
    decisions.value = initialDecisions(loaded)
    plan.value = loaded
  } catch (err: unknown) {
    error.value = message(err, 'The file could not be read.')
  } finally {
    busy.value = null
  }
}

function pick(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  void read(file)
}

async function confirm(): Promise<void> {
  if (!plan.value) return
  busy.value = 'import'
  error.value = ''
  try {
    const result = await cardPackageService.confirmImport(plan.value.import_id, decisions.value)
    toast.success(resultText(result))
    open.value = false
    emit('imported', result)
  } catch (err: unknown) {
    error.value = message(err, 'Import failed.')
  } finally {
    busy.value = null
  }
}
</script>

<template>
  <UiModal
    v-model:open="open"
    title="Import cards or a deck"
    description="Nothing is added before you confirm."
    size="lg"
    :persistent="busy === 'import'"
  >
    <div class="space-y-5">
      <UiNotice v-if="error" tone="danger">{{ error }}</UiNotice>

      <div v-if="busy === 'read'" class="flex items-center justify-center gap-3 py-12" role="status">
        <UiSpinner />
        <span class="wb-body">Checking the file...</span>
      </div>

      <div
        v-else-if="!plan"
        class="flex flex-col items-center gap-3 rounded-xl border border-dashed px-6 py-10 text-center"
        :class="dragging ? 'border-wb-accent bg-wb-accent-soft' : 'border-wb-line bg-wb-canvas'"
        @dragover.prevent="dragging = true"
        @dragleave="dragging = false"
        @drop.prevent="read($event.dataTransfer?.files[0])"
      >
        <p class="wb-body">Drop a .cardz or .deckz file here.</p>
        <UiButton variant="secondary" :icon="FolderOpen" @click="fileInput?.click()">Choose file</UiButton>
      </div>

      <PackageImportPlan v-else v-model:decisions="decisions" :plan="plan" :disabled="busy !== null" />

      <input
        ref="fileInput"
        type="file"
        :accept="PACKAGE_ACCEPT"
        class="hidden"
        aria-label="Card or deck package"
        @change="pick"
      />
    </div>

    <template #footer>
      <UiButton v-if="plan" variant="ghost" :disabled="busy !== null" @click="fileInput?.click()">
        Choose another file
      </UiButton>
      <UiButton variant="ghost" :disabled="busy === 'import'" @click="open = false">
        {{ plan && !changes ? 'Close' : 'Cancel' }}
      </UiButton>
      <UiButton v-if="plan" variant="primary" :icon="Upload" :loading="busy === 'import'" :disabled="!changes" @click="confirm">
        Import
      </UiButton>
    </template>
  </UiModal>
</template>
