<script setup lang="ts">
/** One dice check: what is tried, how hard it is and what comes of it. */
import { computed } from 'vue'
import { Plus, Trash2 } from 'lucide-vue-next'
import ScriptEditor from '@/components/editor/ScriptEditor.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDisclosure from '@/components/ui/UiDisclosure.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import { CHECK_STATS, levelOptions, type AuthoredCheck, type CheckGrade } from './checkTypes'

const props = defineProps<{
  attemptPlaceholder: string
  /** Attributes of the preselected hero, for the chance next to each level. */
  heroStats: Record<string, unknown>
}>()
const emit = defineEmits<{ (e: 'remove'): void }>()
const check = defineModel<AuthoredCheck>({ required: true })

const STAT_OPTIONS = CHECK_STATS.map((stat) => ({ value: stat, label: stat.charAt(0).toUpperCase() + stat.slice(1) }))
const OUTCOMES: { grade: CheckGrade; label: string; placeholder: string }[] = [
  { grade: 'critical', label: 'Critical success', placeholder: 'e.g. He even walks the hero there.' },
  { grade: 'success', label: 'Success', placeholder: 'e.g. He whispers it.' },
  { grade: 'narrow', label: 'Narrow success', placeholder: 'e.g. He wants a favour in return.' },
  { grade: 'failure', label: 'Failure', placeholder: 'e.g. He grows suspicious.' },
  { grade: 'fumble', label: 'Fumble', placeholder: 'e.g. He calls the guard.' },
]

const levels = computed(() => {
  const attribute = Number(props.heroStats[check.value.stat])
  return levelOptions(Number.isFinite(attribute) && attribute > 0 ? attribute : null)
})
</script>

<template>
  <div class="space-y-3 rounded-xl border border-wb-line p-4">
    <div class="flex items-end gap-2">
      <UiField label="What the player tries" class="min-w-0 flex-1">
        <UiInput v-model="check.attempt" maxlength="200" :placeholder="attemptPlaceholder" />
      </UiField>
      <UiIconButton :icon="Trash2" label="Remove check" variant="danger" @click="emit('remove')" />
    </div>
    <div class="grid grid-cols-1 gap-3 md:grid-cols-3">
      <UiField label="Attribute"><UiSelect v-model="check.stat" :options="STAT_OPTIONS" /></UiField>
      <UiField label="Difficulty" hint="In brackets: chance of the preselected hero.">
        <UiSelect v-model="check.difficulty" :options="levels" />
      </UiField>
      <UiField label="ID" hint="Empty = numbered."><UiInput v-model="check.id" mono maxlength="40" placeholder="SECRET_WAY" /></UiField>
    </div>
    <UiField label="What a success reveals" hint="The Game Master learns this only after a success.">
      <UiTextarea v-model="check.secret" :rows="2" maxlength="450" placeholder="e.g. A loose stone behind the altar opens the crypt." />
    </UiField>

    <UiDisclosure label="Outcomes" hint="what each result means">
      <div class="space-y-3">
        <UiField v-for="outcome in OUTCOMES" :key="outcome.grade" :label="outcome.label">
          <UiInput v-model="check.outcomes[outcome.grade]" maxlength="450" :placeholder="outcome.placeholder" />
        </UiField>
      </div>
    </UiDisclosure>

    <UiDisclosure label="Advanced" hint="bonuses, condition, scripts">
      <div class="space-y-4">
        <div class="space-y-2">
          <p class="wb-label">Bonuses</p>
          <div v-for="(bonus, index) in check.bonuses" :key="index" class="grid grid-cols-[1fr_5rem_auto] gap-2 md:grid-cols-[1fr_5rem_1fr_auto]">
            <UiInput v-model="bonus.label" maxlength="60" aria-label="Bonus name" placeholder="The captain's letter" />
            <UiInput v-model.number="bonus.value" type="number" min="-4" max="4" aria-label="Bonus value" />
            <UiInput v-model="bonus.if" mono class="col-span-2 md:col-span-1" aria-label="Bonus condition" placeholder="tw.player.has_item('LETTER')" />
            <UiIconButton :icon="Trash2" label="Remove bonus" variant="danger" @click="check.bonuses.splice(index, 1)" />
          </div>
          <UiButton size="sm" :icon="Plus" :disabled="check.bonuses.length >= 6" @click="check.bonuses.push({ label: '', value: 2, if: '' })">
            Add bonus
          </UiButton>
        </div>
        <UiField label="Condition" hint="Python condition; the check only exists while it is True.">
          <UiInput v-model="check.guard_expression" mono placeholder="tw.flags.get('met_captain')" />
        </UiField>
        <UiToggle v-model="check.retry" label="May be repeated" description="Off: after a failure the same attempt fails until something has changed." />
        <ScriptEditor v-model="check.on_success_script" label="On success script" help-text="Runs after a success. check['grade'] holds the result." min-height="80px" />
        <ScriptEditor v-model="check.on_failure_script" label="On failure script" help-text="Runs after a failure. check['grade'] holds the result." min-height="80px" />
      </div>
    </UiDisclosure>
  </div>
</template>
