<script setup lang="ts">
/**
 * NpcRoutineSection — the character's daily routine: time windows with scene and activity,
 * and a 24-hour preview of who is where.
 */
import { computed, ref } from 'vue'
import { ArrowDown, ArrowUp, Plus, Trash2 } from 'lucide-vue-next'
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import { useEditor } from '@/composables/editor/editorContext'
import { isUnitsSystem, type TimeForm } from '@/utils/timeSettings'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiMenu from '@/components/ui/UiMenu.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import {
  MAX_WINDOWS,
  ROUTINE_TEMPLATES,
  WEEKDAYS,
  emptyWindow,
  routineTimeline,
  toggleDay,
  windowsFromTemplate,
  type RoutineWindow,
  type Weekday,
} from './npcRoutineTypes'

const ef = useEntityFormContext()
const editor = useEditor()

const routine = computed<RoutineWindow[]>(() => ef.localForm.routine as RoutineWindow[])
const sceneOptions = computed(() =>
  (ef.props.referenceOptions || [])
    .filter((entry) => entry.type === 'SCENE')
    .map((entry) => ({ value: entry.id, label: entry.name || entry.id })),
)
const homeSceneId = computed(() => String(ef.localForm.current_scene_id || ''))
const clockOff = computed(() => !editor.form.clock_enabled || isUnitsSystem(editor.form as TimeForm))

const DAY_LABELS: Record<Weekday, string> = { MON: 'Mon', TUE: 'Tue', WED: 'Wed', THU: 'Thu', FRI: 'Fri', SAT: 'Sat', SUN: 'Sun' }
const usesWeekdays = computed(() => routine.value.some((window) => window.days?.length))
const previewDay = ref<Weekday>('MON')
const dayOptions = WEEKDAYS.map((day) => ({ value: day, label: DAY_LABELS[day] }))
const segments = computed(() => routineTimeline(routine.value, usesWeekdays.value ? previewDay.value : null))

function sceneLabel(id: string): string {
  return sceneOptions.value.find((option) => option.value === id)?.label || id || 'No scene'
}

function segmentLabel(index: number | null): string {
  return sceneLabel(index === null ? homeSceneId.value : routine.value[index].scene_id)
}

function segmentTime(minutes: number): string {
  return `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`
}

function addWindow(): void {
  ef.localForm.routine = [...routine.value, emptyWindow()]
}

function removeWindow(index: number): void {
  ef.localForm.routine = routine.value.filter((_, i) => i !== index)
}

function moveUp(index: number): void {
  const next = [...routine.value]
  next.splice(index - 1, 2, next[index], next[index - 1])
  ef.localForm.routine = next
}

const templateItems = computed(() =>
  ROUTINE_TEMPLATES.map((template) => ({
    label: template.label,
    disabled: routine.value.length + template.windows.length > MAX_WINDOWS,
    onSelect: () => {
      ef.localForm.routine = [...routine.value, ...windowsFromTemplate(template, homeSceneId.value)]
    },
  })),
)
</script>

<template>
  <div class="space-y-4 border-t border-wb-line pt-5">
    <div class="flex items-start justify-between gap-3">
      <div>
        <h3 class="wb-subheading">Daily routine</h3>
        <p class="wb-hint">Where this character is at which time of day. Outside all windows it is in its own scene.</p>
      </div>
      <UiMenu :items="templateItems" label="Add from template" />
    </div>

    <UiNotice v-if="clockOff && routine.length" tone="warn">
      Routines need the clock with "Game day and time". Switch it on under Time.
    </UiNotice>

    <div v-if="routine.length" class="space-y-2">
      <UiSelect v-if="usesWeekdays" v-model="previewDay" class="w-28" :options="dayOptions" aria-label="Preview day" />
      <div class="relative h-9 overflow-hidden rounded-md border border-wb-line bg-wb-surface" role="list" aria-label="24-hour preview">
        <div
          v-for="segment in segments"
          :key="segment.start"
          role="listitem"
          class="absolute inset-y-0 flex items-center overflow-hidden border-r border-wb-line px-1.5"
          :class="segment.index === null ? 'text-wb-muted' : 'bg-wb-accent-soft text-wb-body'"
          :style="{ left: `${segment.left}%`, width: `${segment.width}%` }"
          :aria-label="`${segmentTime(segment.start)} to ${segmentTime(segment.end)}: ${segmentLabel(segment.index)}`"
        >
          <span class="wb-hint truncate">{{ segmentLabel(segment.index) }}</span>
        </div>
      </div>
      <div class="wb-hint flex justify-between"><span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>24:00</span></div>
    </div>

    <div v-for="(window, index) in routine" :key="`routine-${index}`" class="space-y-3 rounded-xl border border-wb-line p-4">
      <div class="grid grid-cols-2 gap-3 md:grid-cols-[7rem_7rem_1fr_auto]">
        <UiField label="From"><UiInput v-model="window.from" type="time" /></UiField>
        <UiField label="To"><UiInput v-model="window.to" type="time" /></UiField>
        <UiField label="Scene"><UiSelect v-model="window.scene_id" :options="sceneOptions" placeholder="Scene…" /></UiField>
        <div class="flex items-end gap-1">
          <UiIconButton :icon="ArrowUp" label="Move window up" :disabled="index === 0" @click="moveUp(index)" />
          <UiIconButton :icon="ArrowDown" label="Move window down" :disabled="index === routine.length - 1" @click="moveUp(index + 1)" />
          <UiIconButton :icon="Trash2" label="Remove window" variant="danger" @click="removeWindow(index)" />
        </div>
      </div>
      <UiField label="Activity" hint="The narrator shows the character doing this.">
        <UiInput v-model="window.activity" maxlength="120" placeholder="e.g. kneading dough" />
      </UiField>
      <div class="grid grid-cols-1 gap-3 md:grid-cols-2">
        <UiField label="Position"><UiInput v-model="window.position" maxlength="80" placeholder="e.g. behind the counter" /></UiField>
        <UiField label="Outfit"><UiInput v-model="window.outfit" maxlength="80" placeholder="e.g. a white apron" /></UiField>
      </div>
      <div class="space-y-1">
        <p class="wb-label">Days</p>
        <div class="flex flex-wrap gap-1" role="group" aria-label="Days">
          <UiButton
            v-for="day in WEEKDAYS"
            :key="day"
            size="sm"
            :variant="window.days?.includes(day) ? 'primary' : 'secondary'"
            :aria-pressed="window.days?.includes(day) ?? false"
            @click="window.days = toggleDay(window.days, day)"
          >
            {{ DAY_LABELS[day] }}
          </UiButton>
        </div>
        <p class="wb-hint">None selected = every day. Weekdays need a start date in the time settings.</p>
      </div>
    </div>

    <UiButton size="sm" :icon="Plus" :disabled="routine.length >= MAX_WINDOWS" @click="addWindow">Add time window</UiButton>
    <p v-if="routine.length > 1" class="wb-hint">When windows overlap, the upper one wins.</p>

    <UiToggle
      v-if="routine.length"
      v-model="ef.localForm.stay_while_engaged"
      label="Stays while the player talks to them"
      description="The character leaves for its next window only after the player turned to something else."
    />
  </div>
</template>
