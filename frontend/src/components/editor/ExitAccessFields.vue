<script setup lang="ts">
/**
 * ExitAccessFields — opening hours and "NPC present" access of an exit (WorldExit.access):
 * a closed shop, not a puzzle lock (docs/specs/exit_access.md).
 */
import { computed } from 'vue'
import { Plus, Trash2 } from 'lucide-vue-next'
import { useEditor } from '@/composables/editor/editorContext'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import WeekdayPicker from './WeekdayPicker.vue'
import { MAX_OPEN_HOURS, type ExitAccessForm } from './exitAccessTypes'

const form = defineModel<ExitAccessForm>({ required: true })
const props = defineProps<{ referenceOptions: any[] }>()
const editor = useEditor()

const usesHours = computed(() => form.value.hours.length > 0 || form.value.days.length > 0)
const clockOff = computed(() => !editor.form.clock_enabled || (editor.form.time_system || 'calendar') !== 'calendar')
const isClosing = computed(() => usesHours.value || Boolean(form.value.npc))
const npcOptions = computed(() => [
  { value: '', label: 'Nobody' },
  ...props.referenceOptions
    .filter((option) => String(option.type || '').toUpperCase() === 'NPC')
    .map((option) => ({ value: String(option.id), label: String(option.name || option.id) })),
])
</script>

<template>
  <div class="space-y-3 border-t border-wb-line pt-4">
    <div>
      <h3 class="wb-subheading">Opening hours</h3>
      <p class="wb-hint">
        When this way is open. Outside these hours it is closed, not locked: there is nothing to solve, and the way back out stays open.
        The key item above opens it at any time.
      </p>
    </div>

    <UiNotice v-if="clockOff && usesHours" tone="warn">
      Opening hours need the clock with the calendar time system. Switch it on under Time.
    </UiNotice>

    <div v-for="(entry, index) in form.hours" :key="index" class="flex items-end gap-2">
      <UiField label="Opens"><UiInput v-model="entry.from" type="time" size="sm" /></UiField>
      <UiField label="Closes"><UiInput v-model="entry.to" type="time" size="sm" /></UiField>
      <UiIconButton :icon="Trash2" label="Remove hours" variant="danger" @click="form.hours.splice(index, 1)" />
    </div>
    <UiButton size="sm" :icon="Plus" :disabled="form.hours.length >= MAX_OPEN_HOURS" @click="form.hours.push({ from: '08:00', to: '18:00' })">
      Add hours
    </UiButton>
    <WeekdayPicker v-if="usesHours" v-model="form.days" />

    <div class="grid gap-3 md:grid-cols-2">
      <UiField label="Only while present" hint="Open only while this character is on either side of the exit.">
        <UiSelect v-model="form.npc" size="sm" :options="npcOptions" />
      </UiField>
      <UiField label="Text when closed" hint="Empty: 'It is closed.'">
        <UiInput v-model="form.closed_text" size="sm" maxlength="200" :disabled="!isClosing" placeholder="e.g. The shutters are down." />
      </UiField>
    </div>
  </div>
</template>
