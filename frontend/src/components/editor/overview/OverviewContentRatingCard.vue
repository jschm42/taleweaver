<script setup lang="ts">
import { computed } from 'vue'
import { useEditor } from '@/composables/editor/editorContext'
import UiCard from '@/components/ui/UiCard.vue'
import UiCheckbox from '@/components/ui/UiCheckbox.vue'
import UiField from '@/components/ui/UiField.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'
import { AGE_RATING_OPTIONS, CONTENT_GUIDELINES_MAX_LENGTH, CONTENT_WARNING_OPTIONS } from '@/utils/contentRating'

/** Age rating and content warnings; used by library/import policies and GM guardrails. */
const editor = useEditor()

const ageRating = computed<number | null>({
  get: () => {
    const raw = editor.form.age_rating
    return typeof raw === 'number' ? raw : null
  },
  set: (value) => {
    editor.form.age_rating = typeof value === 'number' ? value : null
  },
})

const contentGuidelines = computed<string>({
  get: () => (typeof editor.form.content_guidelines === 'string' ? editor.form.content_guidelines : ''),
  set: (value) => {
    editor.form.content_guidelines = value
  },
})

const selectedWarnings = computed<Set<string>>(() => {
  const list = Array.isArray(editor.form.content_warnings) ? editor.form.content_warnings : []
  return new Set(list)
})

function toggleWarning(id: string, checked: boolean): void {
  const next = new Set(selectedWarnings.value)
  if (checked) {
    next.add(id)
  } else {
    next.delete(id)
  }
  editor.form.content_warnings = CONTENT_WARNING_OPTIONS
    .map((option) => option.id)
    .filter((optionId) => next.has(optionId))
}
</script>

<template>
  <UiCard
    title="Content rating"
    description="Used by server library and import policies, the narrator's content rules, and exported packages."
  >
    <div class="space-y-5">
      <UiField
        label="Age rating"
        hint="Pick the lowest rating that covers the adventure's themes, visuals, and dialogue. This is your own rating as the author, not an official age rating (USK, FSK or similar)."
      >
        <template #default="{ id }">
          <UiSelect
            :id="id"
            v-model="ageRating"
            :options="AGE_RATING_OPTIONS"
            placeholder="Unrated"
          />
        </template>
      </UiField>

      <UiField
        label="Content guidelines"
        :hint="`Your own rules for every text the narrator writes, on top of the age rating: turn and combat narration, banter, dynamic scenes, choice narration and the epilogue. Up to ${CONTENT_GUIDELINES_MAX_LENGTH} characters.`"
      >
        <template #default="{ id }">
          <UiTextarea
            :id="id"
            v-model="contentGuidelines"
            :rows="3"
            :maxlength="CONTENT_GUIDELINES_MAX_LENGTH"
            placeholder="e.g. No blood. Defeated opponents flee instead of dying. Spiders only appear as friendly characters."
          />
        </template>
      </UiField>

      <div class="space-y-2">
        <p class="wb-label">Content warnings</p>
        <div class="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
          <UiCheckbox
            v-for="option in CONTENT_WARNING_OPTIONS"
            :key="option.id"
            :model-value="selectedWarnings.has(option.id)"
            :label="option.label"
            @update:model-value="(checked) => toggleWarning(option.id, checked)"
          />
        </div>
      </div>
    </div>
  </UiCard>
</template>
