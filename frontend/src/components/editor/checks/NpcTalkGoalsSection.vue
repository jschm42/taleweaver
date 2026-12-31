<script setup lang="ts">
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import UiField from '@/components/ui/UiField.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'
import AuthoredChecksField from './AuthoredChecksField.vue'

/** What the player may talk this character into, and what it never does. */
const ef = useEntityFormContext()
</script>

<template>
  <div class="space-y-6">
    <AuthoredChecksField
      v-model="ef.localForm.checks"
      title="Conversation goals"
      description="What the player can talk this character into, with a dice check. Never make one the only way forward."
      attempt-placeholder="e.g. Talk him into naming the secret way in"
    />
    <UiField label="Red lines" hint="One per line: what this character never does, whatever the player says.">
      <UiTextarea v-model="ef.localForm.red_lines_text" :rows="2" placeholder="e.g. Lets anyone through the gate at night" />
    </UiField>
  </div>
</template>
