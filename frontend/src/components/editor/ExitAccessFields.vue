<script setup lang="ts">
/**
 * ExitAccessFields — opening hours and "NPC present" rule of an exit (WorldExit.access):
 * a closed shop is not a locked door (docs/specs/exit_opening_hours.md).
 */
import { computed } from 'vue'
import { useEditor } from '@/composables/editor/editorContext'
import { isUnitsSystem, type TimeForm } from '@/utils/timeSettings'
import EntityReferenceCombobox from '@/components/editor/EntityReferenceCombobox.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import OpenHoursFields from './OpenHoursFields.vue'
import { type ExitAccessForm } from './exitAccessTypes'

defineProps<{ npcOptions: any[]; fromLabel: string; toLabel: string }>()

const access = defineModel<ExitAccessForm>({ required: true })
const editor = useEditor()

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

    <OpenHoursFields v-model:spans="access.spans" v-model:days="access.days" />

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
