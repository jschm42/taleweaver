<script setup lang="ts">
import { computed } from 'vue'
import { Sparkles } from 'lucide-vue-next'
import { useEditor } from '@/composables/editor/editorContext'
import { FORM_LIMITS, formFieldError } from '@/composables/editor/useEditorFormDraft'
import { usePremiseGenerator } from '@/composables/editor/usePremiseGenerator'
import ReferenceTextarea from '@/components/editor/ReferenceTextarea.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'

/**
 * The premise: the setting frame the Game Master keeps for the whole game, with an AI draft
 * from the plot. Without a premise the Game Master falls back to the whole plot.
 */
const editor = useEditor()
const generator = usePremiseGenerator(editor)
const form = computed(() => editor.form as Record<string, unknown>)

const premise = computed({
  get: (): string => String(form.value.premise ?? ''),
  set: (next: string) => {
    form.value.premise = next
  },
})
const plot = computed((): string => String(form.value.plot ?? ''))
const error = computed(() => formFieldError(form.value, 'premise'))
const hint = computed((): string =>
  premise.value.trim()
    ? 'Sent to the Game Master every turn. World, era, tone, starting situation and goal; no twists.'
    : 'Empty: the Game Master falls back to the whole plot, twists included. Write or draft a premise.',
)
</script>

<template>
  <div class="space-y-2">
    <UiField
      label="Premise (Game Master)"
      :hint="hint"
      :error="error"
      :count="premise.length"
      :max-length="FORM_LIMITS.premise"
    >
      <ReferenceTextarea v-model="premise" :rows="5" :options="editor.referenceOptions || []" />
    </UiField>
    <div class="flex justify-end">
      <UiButton
        variant="ai"
        size="sm"
        :icon="Sparkles"
        :loading="generator.isGenerating.value"
        :disabled="editor.isSaving || !plot.trim()"
        @click="generator.generate()"
      >
        {{ premise.trim() ? 'Redraft from plot' : 'Draft from plot' }}
      </UiButton>
    </div>
  </div>
</template>
