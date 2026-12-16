<script setup lang="ts">
import { computed } from 'vue'
import { Sparkles } from 'lucide-vue-next'
import { useEditor } from '@/composables/editor/editorContext'
import { FORM_LIMITS, formFieldError } from '@/composables/editor/useEditorFormDraft'
import { useGmSummaryGenerator } from '@/composables/editor/useGmSummaryGenerator'
import FormTextField from '@/components/editor/overview/FormTextField.vue'
import ReferenceTextarea from '@/components/editor/ReferenceTextarea.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiField from '@/components/ui/UiField.vue'
import UiToggle from '@/components/ui/UiToggle.vue'

/**
 * The full story text next to its GM summary (the condensed text the Game Master gets as world
 * context), the switch between them and a rough token preview.
 */
const editor = useEditor()
const generator = useGmSummaryGenerator(editor)
const form = computed(() => editor.form as Record<string, unknown>)

const story = computed((): string => String(form.value.original_prompt ?? ''))
const summary = computed({
  get: (): string => String(form.value.gm_summary ?? ''),
  set: (next: string) => {
    form.value.gm_summary = next
  },
})
const useSummary = computed({
  get: (): boolean => form.value.use_gm_summary !== false,
  set: (next: boolean) => {
    form.value.use_gm_summary = next
  },
})
const summaryError = computed(() => formFieldError(form.value, 'gm_summary'))

/** Rough token count: four characters per token, as on the server. */
function tokens(text: string): number {
  const trimmed = text.trim()
  return trimmed ? Math.ceil(trimmed.length / 4) : 0
}

const sourceNote = computed((): string => {
  if (!summary.value.trim()) return 'No GM summary yet: the full text is used.'
  if (!useSummary.value) return 'Prompt currently uses the full story text (switch is off).'
  const saved = Math.max(0, tokens(story.value) - tokens(summary.value))
  return `Prompt currently uses the GM summary (saves ~${saved} tokens).`
})
</script>

<template>
  <UiCard
    title="Story text & GM summary"
    description="The Game Master receives the GM summary as world context. The full story text stays for editing and for regenerating the summary; adventures without a summary use the full text."
  >
    <div class="space-y-6">
      <UiToggle
        v-model="useSummary"
        label="Use GM summary in prompts"
        description="Off: the Game Master receives the full story text, which is also used automatically while no summary exists."
      />
      <div class="grid gap-6 lg:grid-cols-2">
        <FormTextField
          field="original_prompt"
          label="Full story text"
          hint="The complete story idea. Kept for editing and for regenerating the summary."
          :rows="12"
        />
        <div class="space-y-2">
          <UiField
            label="GM summary"
            hint="Sent to the Game Master instead of the full story text. Secrets and twists stay in."
            :error="summaryError"
            :count="summary.length"
            :max-length="FORM_LIMITS.gm_summary"
          >
            <ReferenceTextarea v-model="summary" :rows="12" :options="editor.referenceOptions || []" />
          </UiField>
          <div class="flex justify-end">
            <UiButton
              variant="ai"
              size="sm"
              :icon="Sparkles"
              :loading="generator.isGenerating.value"
              :disabled="editor.isSaving || !story.trim()"
              @click="generator.generate()"
            >
              {{ summary.trim() ? 'Regenerate' : 'Generate summary' }}
            </UiButton>
          </div>
        </div>
      </div>
      <div class="space-y-1">
        <p class="wb-hint">
          Full text: ~{{ tokens(story) }} tokens · Summary: ~{{ tokens(summary) }} tokens
        </p>
        <p class="wb-hint">{{ sourceNote }}</p>
      </div>
    </div>
  </UiCard>
</template>
