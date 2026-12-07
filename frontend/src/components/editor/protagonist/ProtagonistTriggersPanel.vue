<script setup lang="ts">
import TriggerScriptField from '@/components/editor/entity/TriggerScriptField.vue'
import UiSection from '@/components/ui/UiSection.vue'
import type { AdventureCharacter } from '@/types/heroes'

/** Scripts and narration cues that run when the character's HP or status effects change. */
const character = defineModel<AdventureCharacter>({ required: true })
</script>

<template>
  <div class="space-y-8">
    <p class="wb-body text-wb-muted">Scripts and narration cues that run while this character is played. Leave empty when not needed.</p>

    <UiSection title="HP change" description="Runs when the hero's HP changes, e.g. to start a low-health event.">
      <TriggerScriptField
        v-model:script="character.on_hp_change_script"
        v-model:text="character.on_hp_change_text"
        label="On HP change"
        help="Executed immediately when the hero's HP changes (e.g. check if HP <= 0)."
        context="protagonist_hp_change"
        min-height="120px"
        text-placeholder="e.g. Your vision flashes red as agonizing pain shoots through your body."
      />
    </UiSection>

    <UiSection
      title="Status change"
      description="Runs when status effects or conditions change."
      class="border-t border-wb-line pt-6"
    >
      <TriggerScriptField
        v-model:script="character.on_status_change_script"
        v-model:text="character.on_status_change_text"
        label="On status change"
        help="Executed immediately when the hero's status effects or conditions change."
        context="protagonist_status_change"
        min-height="120px"
        text-placeholder="e.g. A tingling sensation spreads across your skin as your condition shifts."
      />
    </UiSection>
  </div>
</template>
