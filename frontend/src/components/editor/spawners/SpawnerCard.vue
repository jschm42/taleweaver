<script setup lang="ts">
/** One spawner of a scene: who comes, how many, when, and how fast a defeated one is replaced. */
import { Trash2 } from 'lucide-vue-next'
import EntityReferenceCombobox, { type ReferenceOption } from '@/components/editor/EntityReferenceCombobox.vue'
import OpenHoursFields from '@/components/editor/OpenHoursFields.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import { MAX_COPIES, nightSpan, type SpawnerForm } from './spawnerTypes'

defineProps<{ npcOptions: ReferenceOption[]; clockOff: boolean }>()
const emit = defineEmits<{ remove: [] }>()
const spawner = defineModel<SpawnerForm>({ required: true })
</script>

<template>
  <div class="space-y-3 rounded-xl border border-wb-line p-3">
    <div class="flex items-end gap-2">
      <UiField label="Character" class="min-w-0 flex-1">
        <EntityReferenceCombobox v-model="spawner.npc_id" :options="npcOptions" placeholder="Choose an NPC" :enable-search="true" />
      </UiField>
      <UiField label="Copies" class="w-20">
        <UiInput v-model="spawner.count" type="number" size="sm" min="1" :max="MAX_COPIES" />
      </UiField>
      <UiIconButton :icon="Trash2" label="Remove spawner" variant="danger" @click="emit('remove')" />
    </div>
    <div class="grid gap-3 md:grid-cols-2">
      <UiField label="Place in the scene">
        <UiInput v-model="spawner.position" size="sm" maxlength="255" placeholder="e.g. between the willows" />
      </UiField>
      <UiField label="Replaced after" hint="Time since the defeat: 8h, 1d or 2u (units). Empty = never.">
        <UiInput v-model="spawner.respawn_after" size="sm" maxlength="40" placeholder="never" />
      </UiField>
    </div>
    <UiNotice v-if="clockOff && spawner.spans.length" tone="warn">
      Hours need the clock with "Game day and time". Switch it on under Time, or use a condition.
    </UiNotice>
    <OpenHoursFields v-model:spans="spawner.spans" v-model:days="spawner.days" from-label="From" to-label="Until" noun="hours" :new-span="nightSpan" />
    <UiField label="Only if" hint="Python condition. While it is False, the copies are gone.">
      <UiInput v-model="spawner.guard_expression" size="sm" class="font-mono" placeholder="e.g. tw.vars.get('pact') != True" />
    </UiField>
  </div>
</template>
