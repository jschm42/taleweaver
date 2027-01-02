<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import UiCheckbox from '@/components/ui/UiCheckbox.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiRadioCards from '@/components/ui/UiRadioCards.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import { openRouterService, type ModelRole, type ModelSet, type ModelSetId } from '@/services/openRouterService'
import { settingsService } from '@/services/settingsService'
import { configState } from '@/store/config'
import { costLabel, setInUse } from '@/utils/openRouterConnect'

/** Choose one of the suggested model sets. `keep` leaves the configured models alone. */
export type ModelSetChoice = ModelSetId | 'keep' | ''

const choice = defineModel<ModelSetChoice>('choice', { required: true })
const images = defineModel<boolean>('images', { required: true })

const props = defineProps<{
  /** Offers to keep the models in use (setup assistant on a configured server). */
  allowKeep?: boolean
}>()

const ROLES: { label: string; roles: ModelRole[] }[] = [
  { label: 'Rules and quick checks', roles: ['fast'] },
  { label: 'Storytelling', roles: ['story'] },
  { label: 'Creating adventures', roles: ['builder'] },
]
const IMAGE_ROLES: { label: string; roles: ModelRole[] }[] = [
  { label: 'Scenes and characters', roles: ['image_detailed'] },
  { label: 'Items', roles: ['image_quick'] },
]

const sets = ref<ModelSet[]>([])
const isLoading = ref(true)
const error = ref('')

const inUse = computed(() => setInUse(sets.value, settingsService.llmForm.value))
const canKeep = computed((): boolean => Boolean(props.allowKeep) && configState.hasLlmConfig && !inUse.value)
const selected = computed(() => sets.value.find((set) => set.id === choice.value) ?? null)
const rows = computed(() => {
  const models = selected.value?.models ?? []
  return [...ROLES, ...(images.value ? IMAGE_ROLES : [])].map(({ label, roles }) => ({
    label,
    name: models.filter((model) => roles.includes(model.role)).map((model) => model.name).join(', '),
  }))
})
const options = computed(() => [
  ...(canKeep.value ? [{ value: 'keep' as ModelSetChoice, label: 'Keep my models', description: 'Change nothing.' }] : []),
  ...sets.value.map((set) => ({
    value: set.id as ModelSetChoice,
    label: set.recommended ? `${set.title} (recommended)` : set.title,
    description: [set.description, costLabel(set)].filter(Boolean).join(' '),
  })),
])

function preselect(): void {
  if (choice.value) return
  const recommended = sets.value.find((set) => set.recommended)
  choice.value = canKeep.value ? 'keep' : (inUse.value ?? recommended)?.id ?? ''
}

async function load(): Promise<void> {
  isLoading.value = true
  error.value = ''
  try {
    sets.value = await openRouterService.modelSets()
    preselect()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'The suggestions could not be loaded.'
  } finally {
    isLoading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="space-y-4">
    <div v-if="isLoading" class="flex items-center gap-2 wb-body text-wb-muted"><UiSpinner size="sm" /> Loading suggestions…</div>
    <UiNotice v-else-if="error" tone="danger">
      {{ error }}
      <template #action><UiButton size="sm" @click="load">Try again</UiButton></template>
    </UiNotice>
    <template v-else>
      <UiRadioCards v-model="choice" :options="options" label="Suggested models" :columns="canKeep ? 2 : 3" />
      <template v-if="selected">
        <UiCheckbox v-model="images" label="Draw images too" description="Scenes, characters and items. Every image costs a few cents or less." />
        <dl class="divide-y divide-wb-line border-y border-wb-line">
          <div v-for="row in rows" :key="row.label" class="flex flex-wrap justify-between gap-x-4 py-2">
            <dt class="wb-hint">{{ row.label }}</dt>
            <dd class="wb-label !text-wb-strong">{{ row.name }}</dd>
          </div>
        </dl>
      </template>
    </template>
  </div>
</template>
