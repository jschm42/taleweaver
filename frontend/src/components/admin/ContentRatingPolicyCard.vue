<script setup lang="ts">
import UiCard from '@/components/ui/UiCard.vue'
import UiField from '@/components/ui/UiField.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import type { LibrarySettings } from '@/services/librarySettingsService'
import { AGE_RATING_OPTIONS } from '@/utils/contentRating'

/** Server-wide age rating policy shared by adventures, cards, and decks. */
const settings = defineModel<LibrarySettings>({ required: true })
</script>

<template>
  <UiCard
    title="Content rating policy"
    description="Controls which adventures, cards, and decks appear on this server."
  >
    <div class="space-y-5">
      <UiField
        label="Maximum allowed age rating"
        hint="Content rated above this limit is hidden in the libraries; adventures above it are rejected on import."
      >
        <template #default="{ id }">
          <UiSelect
            :id="id"
            v-model="settings.max_age_rating"
            :options="AGE_RATING_OPTIONS"
          />
        </template>
      </UiField>
      <UiToggle
        v-model="settings.allow_unrated"
        label="Allow unrated content"
        description="Show unrated adventures, cards, and decks in the libraries, and allow importing unrated adventures."
      />
      <UiToggle
        v-model="settings.enforce_age_rating_everywhere"
        label="Restrict already imported content"
        description="Also hide already imported adventures, cards, and decks above the allowed age rating (or unrated when disallowed)."
      />
      <UiNotice tone="info" title="Generated text is not affected">
        This setting only filters adventures, cards, and decks by their age rating. Text generated
        at runtime (story narration, dialogue, banter, or AI drafts) is not guaranteed to match the
        rating and strongly depends on the LLM you use.
      </UiNotice>
    </div>
  </UiCard>
</template>
