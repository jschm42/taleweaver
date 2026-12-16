<script setup lang="ts">
import FormTextField from '@/components/editor/overview/FormTextField.vue'
import OverviewPremiseField from '@/components/editor/overview/OverviewPremiseField.vue'
import UiCard from '@/components/ui/UiCard.vue'

/**
 * The premise the Game Master gets, the author's plot overview, the world's special rules and
 * the opening text (docs/specs/gm_context.md).
 */
</script>

<template>
  <UiCard
    title="Story"
    description="The Game Master gets the premise, the rules and the active chapter (with its GM brief), never the whole plot. Players see the intro once at the start."
  >
    <div class="space-y-6">
      <OverviewPremiseField />
      <FormTextField
        field="plot"
        label="Plot (author overview)"
        hint="The whole arc for you and the AI tools; the Game Master never sees it. Put chapter secrets into each chapter's GM brief. Reference entities with ##ID."
        placeholder="The main plotline, hidden goals, and core narrative..."
        :rows="8"
        generatable
      />
      <FormTextField
        field="rules"
        label="World rules"
        hint="Special rules the Game Master enforces in this world."
        placeholder="Special rules for this world..."
        :rows="5"
        generatable
      />
      <FormTextField
        field="intro_text"
        label="Intro text"
        hint="Shown once when a session starts."
        placeholder="The opening scene players read before their first move..."
        :rows="6"
        generatable
      />
    </div>
  </UiCard>
</template>
