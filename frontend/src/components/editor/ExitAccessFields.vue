<script setup lang="ts">
/**
 * ExitAccessFields — opening hours and "NPC present" rule of an exit (WorldExit.access):
 * a closed shop is not a locked door (docs/specs/exit_opening_hours.md).
 */
import { computed } from 'vue'
import { Plus, Trash2 } from 'lucide-vue-next'
import { useEditor } from '@/composables/editor/editorContext'
import { isUnitsSystem, type TimeForm } from '@/utils/timeSettings'
import EntityReferenceCombobox from '@/components/editor/EntityReferenceCombobox.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import { WEEKDAYS, toggleDay, type Weekday } from './entity/npcRoutineTypes'
import { MAX_SPANS, emptySpan, type ExitAccessForm } from './exitAccessTypes'

defineProps<{ npcOptions: any[]; fromLabel: string; toLabel: string }>()

const access = defineModel<ExitAccessForm>({ required: true })
const editor = useEditor()

const DAY_LABELS: Record<Weekday, string> = { MON: 'Mon', TUE: 'Tue', WED: 'Wed', THU: 'Thu', FRI: 'Fri', SAT: 'Sat', SUN: 'Sun' }
const clockOff = computed(() => !editor.form.clock_enabled || isUnitsSystem(editor.form as TimeForm))
const hasRule = computed(() => access.value.spans.length > 0 || Boolean(access.value.requires_npc_present))
</script>

<template>
  <div class="space-y-3 border-t border-wb-line pt-4">
    <div>
      <h4 class="wb-subheading">Opening hours</h4>
      <p class="wb-hint">
        For shops and gates that close without being locked. Applies on the way from {{ fromLabel }} to {{ toLabel }};
        the way back is always free. A carried unlock item opens it at any time.
      </p>
    </div>

    <UiNotice v-if="clockOff && access.spans.length" tone="warn">
      Opening hours need the clock with "Game day and time". Switch it on under Time.
    </UiNotice>

    <div v-for="(span, index) in access.spans" :key="`span-${index}`" class="flex items-end gap-2">
      <UiField label="Opens" class="w-32"><UiInput v-model="span.from" type="time" size="sm" /></UiField>
      <UiField label="Closes" class="w-32"><UiInput v-model="span.to" type="time" size="sm" /></UiField>
      <UiIconButton :icon="Trash2" label="Remove opening hours" variant="danger" @click="access.spans.splice(index, 1)" />
    </div>
    <UiButton size="sm" :icon="Plus" :disabled="access.spans.length >= MAX_SPANS" @click="access.spans.push(emptySpan())">
      Add opening hours
    </UiButton>

    <div v-if="access.spans.length" class="space-y-1">
      <p class="wb-label">Days</p>
      <div class="flex flex-wrap gap-1" role="group" aria-label="Days">
        <UiButton
          v-for="day in WEEKDAYS"
          :key="day"
          size="sm"
          :variant="access.days.includes(day) ? 'primary' : 'secondary'"
          :aria-pressed="access.days.includes(day)"
          @click="access.days = toggleDay(access.days, day)"
        >
          {{ DAY_LABELS[day] }}
        </UiButton>
      </div>
      <p class="wb-hint">None selected = every day. Weekdays need a start date in the time settings.</p>
    </div>

    <div class="grid gap-3 md:grid-cols-2">
      <UiField label="Only while this character is there" hint="In either of the two scenes, visible and not defeated.">
        <EntityReferenceCombobox
          v-model="access.requires_npc_present"
          :options="npcOptions"
          placeholder="Nobody needed"
          :enable-search="true"
        />
      </UiField>
      <UiField label="Text while closed" hint="Told to the player; the next opening time is added.">
        <UiInput v-model="access.closed_text" size="sm" maxlength="255" :disabled="!hasRule" placeholder="e.g. The shutters are down." />
      </UiField>
    </div>
  </div>
</template>
