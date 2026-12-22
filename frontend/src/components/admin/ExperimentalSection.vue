<script setup lang="ts">
import { cloneValue, useDraft } from '@/composables/useDraft'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiField from '@/components/ui/UiField.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSaveBar from '@/components/ui/UiSaveBar.vue'
import UiToggle from '@/components/ui/UiToggle.vue'

const props = defineProps<{
  gameForm: { whisper_model: string; talewyrd_enabled?: boolean }
  isSubmitting: boolean
}>()

const emit = defineEmits<{
  (e: 'save', payload: { whisper_model: string; talewyrd_enabled: boolean }): void
}>()

const { draft, isDirty, changedCount, reset } = useDraft(() => ({
  whisper_model: props.gameForm.whisper_model || 'tiny',
  talewyrd_enabled: Boolean(props.gameForm.talewyrd_enabled),
}))
</script>

<template>
  <div class="space-y-6">
    <PageHeader
      title="Experimental"
      description="Optional side-project features that are still evolving and off by default."
    />

    <UiNotice tone="warn" title="Experimental features">
      Rules, data formats, and saved items for experimental features may change before they become
      permanent. Enable them only if you want to preview work in progress.
    </UiNotice>

    <UiCard title="TaleClash card and dice game">
      <template #actions>
        <UiBadge tone="warn">Experimental</UiBadge>
      </template>
      <div class="space-y-4">
        <p class="wb-body text-wb-muted">
          Standalone portal duels against characters from &ldquo;My characters&rdquo;, plus the
          &ldquo;My cards&rdquo; collection and &ldquo;My decks&rdquo; builder. Turning this off
          hides TaleClash from all players and blocks its API endpoints.
        </p>
        <UiField
          label="Enable TaleClash in the portal"
          hint="Saved decks and duels remain in the database when switched off."
        >
          <UiToggle v-model="draft.talewyrd_enabled" label="Enable TaleClash" />
        </UiField>
      </div>
    </UiCard>

    <UiSaveBar
      :dirty="isDirty"
      :count="changedCount"
      :saving="isSubmitting"
      @save="emit('save', cloneValue(draft))"
      @discard="reset"
    />
  </div>
</template>
