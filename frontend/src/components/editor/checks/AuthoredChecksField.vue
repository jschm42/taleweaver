<script setup lang="ts">
/** The dice checks of a character, item, scene or exit (docs/specs/dice_checks.md, section 5). */
import { computed } from 'vue'
import { Plus } from 'lucide-vue-next'
import { useEditor } from '@/composables/editor/editorContext'
import UiButton from '@/components/ui/UiButton.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import AuthoredCheckForm from './AuthoredCheckForm.vue'
import { MAX_CHECKS, emptyCheck, type AuthoredCheck } from './checkTypes'

withDefaults(defineProps<{ title?: string; description: string; attemptPlaceholder: string }>(), { title: 'Dice checks' })
const checks = defineModel<AuthoredCheck[]>({ required: true })

const editor = useEditor()
const isRpg = computed(() => editor.form.rule_enforcement_mode === 'rpg')
const heroStats = computed<Record<string, unknown>>(() => editor.debugData?.protagonist ?? {})
</script>

<template>
  <div class="space-y-3">
    <div>
      <h4 class="wb-subheading">{{ title }}</h4>
      <p class="wb-hint">{{ description }}</p>
    </div>
    <UiNotice v-if="!isRpg && checks.length" tone="warn">Dice checks only work in the rule mode RPG.</UiNotice>
    <AuthoredCheckForm
      v-for="(_, index) in checks"
      :key="index"
      v-model="checks[index]"
      :attempt-placeholder="attemptPlaceholder"
      :hero-stats="heroStats"
      @remove="checks.splice(index, 1)"
    />
    <UiButton size="sm" :icon="Plus" :disabled="checks.length >= MAX_CHECKS" @click="checks.push(emptyCheck())">Add check</UiButton>
  </div>
</template>
