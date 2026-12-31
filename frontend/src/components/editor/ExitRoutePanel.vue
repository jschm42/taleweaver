<script setup lang="ts">
import ExitAccessFields from '@/components/editor/ExitAccessFields.vue'
import AuthoredChecksField from '@/components/editor/checks/AuthoredChecksField.vue'
import { checksForm, checksPayload } from '@/components/editor/checks/checkTypes'
import { accessForm, accessPayload } from '@/components/editor/exitAccessTypes'
import ExitTravelFields from '@/components/editor/ExitTravelFields.vue'
import { ref, watch, computed } from 'vue'
import { cloneValue } from '@/composables/useDraft'
import { useAssistantFormDraft } from '@/composables/editor/assistant/assistantPages'
import {
  entityService,
  type EntityEditData,
} from '@/services/entityService'
import { notificationService } from '@/services/notificationService'
import ReferenceTextarea from '@/components/editor/ReferenceTextarea.vue'
import EntityReferenceCombobox from '@/components/editor/EntityReferenceCombobox.vue'
import DynamicZoneFields, { type DynamicZoneForm } from '@/components/editor/DynamicZoneFields.vue'
import { ArrowLeft } from 'lucide-vue-next'

const props = defineProps<{
  adventureId: string
  exitId: string
  debugData: any
  referenceOptions: any[]
  isSaving: boolean
  isDeletingRouteAsset: boolean
  returnTabLabel?: string
}>()

const emit = defineEmits<{
  (e: 'refresh'): void
  (e: 'request-delete-exit', exitId: string): void
  (e: 'back'): void
}>()

const routeExitDetails = computed<any | null>(() => {
  const exitId = String(props.exitId || '').trim()
  const exits = Array.isArray(props.debugData?.exits) ? props.debugData.exits : []
  if (!exitId) return null
  return exits.find((worldExit: any) => String(worldExit.id) === exitId) || null
})

const activeTab = ref<'general' | 'lock' | 'dynamic'>('general')

const exitEditForm = ref({
  label: '',
  lock_description: '',
  exit_type: 'one_way' as 'one_way' | 'bidirectional',
  is_revealed: false,
  companions_allowed: true,
  travel_minutes: null as number | null,
  travel_label: '',
  code_to_unlock: '',
  item_to_unlock: '',
  rule_to_unlock: '',
  dynamic_zone: null as DynamicZoneForm | null,
  access: accessForm(null),
  checks: checksForm(null),
})

watch(
  () => routeExitDetails.value,
  (exitData) => {
    if (!exitData) {
      exitEditForm.value = {
        label: '',
        lock_description: '',
        exit_type: 'one_way',
        is_revealed: false,
        companions_allowed: true,
        travel_minutes: null,
        travel_label: '',
        code_to_unlock: '',
        item_to_unlock: '',
        rule_to_unlock: '',
        dynamic_zone: null,
        access: accessForm(null),
        checks: checksForm(null),
      }
      return
    }
    exitEditForm.value = {
      label: String(exitData.label || ''),
      lock_description: String(exitData.lock_description || ''),
      exit_type: String(exitData.exit_type || 'one_way').toLowerCase() === 'bidirectional' ? 'bidirectional' : 'one_way',
      is_revealed: Boolean(exitData.is_revealed),
      companions_allowed: exitData.companions_allowed !== false,
      travel_minutes: Number(exitData.travel_minutes) > 0 ? Number(exitData.travel_minutes) : null,
      travel_label: String(exitData.travel_label || ''),
      code_to_unlock: String(exitData.code_to_unlock || ''),
      item_to_unlock: String(exitData.item_to_unlock || ''),
      rule_to_unlock: String(exitData.rule_to_unlock || ''),
      dynamic_zone: exitData.dynamic_zone ? { ...exitData.dynamic_zone } : null,
      access: accessForm(exitData.access),
      checks: checksForm(exitData.checks),
    }
  },
  { immediate: true }
)

// The form as it was last filled, to tell the assistant what is not saved yet.
const filledForm = ref(cloneValue(exitEditForm.value))
watch(routeExitDetails, () => {
  filledForm.value = cloneValue(exitEditForm.value)
})
useAssistantFormDraft({ kind: () => 'exit', draft: () => exitEditForm.value, saved: () => filledForm.value })

const itemReferenceOptions = computed(() => {
  const source = props.referenceOptions || []
  return source
    .filter((option) => String(option.type || '').toUpperCase() === 'OBJECT')
    .map((option) => ({
      ...option,
      name: option.name || option.id || '',
    }))
})

const npcReferenceOptions = computed(() =>
  (props.referenceOptions || []).filter((option) => String(option.type || '').toUpperCase() === 'NPC'),
)

function sceneName(sceneId: unknown): string {
  const id = String(sceneId || '')
  const scene = (props.referenceOptions || []).find((option) => option.type === 'SCENE' && option.id === id)
  return scene?.name || id
}

const hasGate = computed(() => {
  return Boolean(
    (exitEditForm.value.code_to_unlock || '').trim()
    || (exitEditForm.value.item_to_unlock || '').trim()
    || (exitEditForm.value.rule_to_unlock || '').trim()
  )
})

const isFormInvalid = computed(() => {
  // Required: the label names the passage itself ("an old rusty gate").
  const labelText = (exitEditForm.value.label || '').trim()
  if (!labelText || labelText.length > 100) return true
  if ((exitEditForm.value.lock_description || '').length > 255) return true
  if ((exitEditForm.value.code_to_unlock || '').length > 32) return true
  if ((exitEditForm.value.rule_to_unlock || '').length > 500) return true
  if (hasGate.value && !(exitEditForm.value.lock_description || '').trim()) return true
  if (exitEditForm.value.dynamic_zone && !(exitEditForm.value.dynamic_zone.theme || '').trim()) return true
  return false
})

const localIsSaving = ref(false)

async function saveRouteExit() {
  const exit = routeExitDetails.value
  if (!exit) return
  if (isFormInvalid.value) return

  const trimmedLabel = exitEditForm.value.label.trim()
  const trimmedLockDesc = exitEditForm.value.lock_description.trim()
  const rawCode = exitEditForm.value.code_to_unlock
  const rawItem = exitEditForm.value.item_to_unlock
  const rawRule = exitEditForm.value.rule_to_unlock

  const payload: EntityEditData = {
    target_type: 'exit',
    target_id: String(exit.id),
    name: trimmedLabel,
    description: trimmedLockDesc,
    exit_type: exitEditForm.value.exit_type,
    revealed: exitEditForm.value.is_revealed,
    dynamic_zone: exitEditForm.value.dynamic_zone ?? null,
    companions_allowed: exitEditForm.value.companions_allowed,
    travel_minutes: exitEditForm.value.travel_minutes ?? 0,
    travel_label: exitEditForm.value.travel_label.trim(),
    access: accessPayload(exitEditForm.value.access),
    checks: checksPayload(exitEditForm.value.checks),
    code_to_unlock: rawCode,
    item_to_unlock: rawItem,
    rule_to_unlock: rawRule,
    locked: Boolean(rawCode || rawItem || rawRule),
  }

  localIsSaving.value = true
  try {
    await entityService.saveEntityText(props.adventureId, payload)
    notificationService.add('Exit updated.', 'success')
    emit('refresh')
  } catch (error: any) {
    notificationService.add(error?.message || 'Failed to update exit.', 'error')
  } finally {
    localIsSaving.value = false
  }
}
</script>

<template>
  <section class="bg-slate-900/40 border border-white/10 rounded-2xl p-5 space-y-4">
    <div class="flex items-center justify-between gap-3 border-b border-white/10 pb-3">
      <button
        class="flex items-center gap-2 px-3 py-1.5 text-xs font-black uppercase tracking-[0.15em] rounded-lg border border-white/10 bg-slate-900/40 text-slate-300 hover:text-white hover:bg-white/5 transition-all"
        @click="emit('back')"
      >
        <ArrowLeft class="w-4 h-4" />
        Back to {{ props.returnTabLabel || 'Map' }}
      </button>
      <button
        class="px-3 py-2 text-xs font-bold rounded-lg border border-red-500/40 text-red-300 hover:bg-red-500/10 disabled:opacity-50"
        :disabled="isDeletingRouteAsset"
        @click="emit('request-delete-exit', exitId)"
      >
        Delete Exit
      </button>
    </div>

    <div>
      <p class="text-xs uppercase tracking-widest text-emerald-300">Exit Route</p>
      <h3 class="text-lg font-bold text-white">{{ routeExitDetails?.label || `→ ${routeExitDetails?.to_scene_id || 'Exit'}` }}</h3>
      <p class="text-sm text-slate-300 mt-1">
        {{ routeExitDetails?.from_scene_id }} -> {{ routeExitDetails?.to_scene_id }}
      </p>
    </div>

    <div class="flex flex-wrap gap-2 border-b border-white/10">
      <button
        type="button"
        :class="[
          'px-3 py-1.5 text-xs font-bold rounded-t-lg border-b-2 transition-colors',
          activeTab === 'general'
            ? 'border-emerald-400 text-white bg-slate-900/70'
            : 'border-transparent text-slate-400 hover:text-slate-200',
        ]"
        @click="activeTab = 'general'"
      >
        General
      </button>
      <button
        type="button"
        :class="[
          'px-3 py-1.5 text-xs font-bold rounded-t-lg border-b-2 transition-colors',
          activeTab === 'lock'
            ? 'border-emerald-400 text-white bg-slate-900/70'
            : 'border-transparent text-slate-400 hover:text-slate-200',
        ]"
        @click="activeTab = 'lock'"
      >
        Lock &amp; Access
      </button>
      <button
        type="button"
        :class="[
          'px-3 py-1.5 text-xs font-bold rounded-t-lg border-b-2 transition-colors flex items-center gap-1.5',
          activeTab === 'dynamic'
            ? 'border-emerald-400 text-white bg-slate-900/70'
            : 'border-transparent text-slate-400 hover:text-slate-200',
        ]"
        @click="activeTab = 'dynamic'"
      >
        <span>Dynamic Zone</span>
        <span v-if="exitEditForm.dynamic_zone" class="w-1.5 h-1.5 rounded-full bg-emerald-400" />
      </button>
    </div>

    <template v-if="activeTab === 'general'">
      <div class="grid md:grid-cols-2 gap-3 text-slate-200">
        <label class="text-xs text-slate-300 space-y-1">
          <div class="flex justify-between items-center">
            <span>Label <span class="text-red-400">*</span></span>
            <span :class="['text-[10px] font-mono', (exitEditForm.label || '').length > 100 || !(exitEditForm.label || '').trim() ? 'text-red-500 font-bold' : 'text-emerald-500/40']">
              {{ (exitEditForm.label || '').length }} / 100
            </span>
          </div>
          <input
            v-model="exitEditForm.label"
            maxlength="100"
            placeholder="e.g. an old rusty gate"
            title="Name the passage itself, e.g. 'an old rusty gate'. A two-way exit shows the same label on both sides, so never name the destination ('Way to the lab'); the game adds the target once it was visited."
            class="w-full bg-slate-950 border border-white/10 rounded px-2 py-1 text-sm text-white placeholder:text-slate-600 focus:border-emerald-500 outline-none"
          />
        </label>
        <label class="text-xs text-slate-300 space-y-1">
          <span>Type</span>
          <select v-model="exitEditForm.exit_type" class="w-full bg-slate-950 border border-white/10 rounded px-2 py-1 text-sm text-white focus:border-emerald-500 outline-none">
            <option value="one_way">one_way</option>
            <option value="bidirectional">bidirectional</option>
          </select>
        </label>
      </div>

      <label class="flex items-center gap-2 text-xs text-slate-300 cursor-pointer select-none" title="The target scene's name and image are shown on the exit tile and the map from the start, before the player has been there (e.g. a signposted door or a gate with a view).">
        <input v-model="exitEditForm.is_revealed" type="checkbox" class="accent-emerald-500" />
        <span>Revealed <span class="text-slate-500">(target known from the start)</span></span>
      </label>

      <label class="flex items-center gap-2 text-xs text-slate-300 cursor-pointer select-none" title="Turn off for a solo passage (a narrow vent, a door only the protagonist may pass): the companion stays behind when the protagonist uses this exit.">
        <input v-model="exitEditForm.companions_allowed" type="checkbox" class="accent-emerald-500" />
        <span>Companions may follow <span class="text-slate-500">(off = solo passage)</span></span>
      </label>

      <ExitTravelFields
        v-model:minutes="exitEditForm.travel_minutes"
        v-model:label="exitEditForm.travel_label"
      />
    </template>

    <template v-else-if="activeTab === 'lock'">
      <label class="text-xs text-slate-300 space-y-1 block">
        <div class="flex justify-between items-center">
          <span>Lock Description<span v-if="hasGate" class="text-red-400"> *</span></span>
          <span :class="['text-[10px] font-mono', (exitEditForm.lock_description || '').length > 255 ? 'text-red-500 font-bold' : 'text-emerald-500/40']">
            {{ (exitEditForm.lock_description || '').length }} / 255
          </span>
        </div>
        <ReferenceTextarea
          v-model="exitEditForm.lock_description"
          :rows="3"
          :options="referenceOptions"
          :maxlength="255"
          class-name="w-full bg-slate-950 border border-white/10 rounded px-2 py-1 text-sm text-white focus:border-emerald-500 outline-none"
        />
      </label>

      <div class="grid md:grid-cols-2 gap-3 text-slate-200">
        <label class="text-xs text-slate-300 space-y-1">
          <div class="flex justify-between items-center">
            <span>Code To Unlock</span>
            <span :class="['text-[10px] font-mono', (exitEditForm.code_to_unlock || '').length > 32 ? 'text-red-500 font-bold' : 'text-emerald-500/40']">
              {{ (exitEditForm.code_to_unlock || '').length }} / 32
            </span>
          </div>
          <input v-model="exitEditForm.code_to_unlock" maxlength="32" class="w-full bg-slate-950 border border-white/10 rounded px-2 py-1 text-sm text-white focus:border-emerald-500 outline-none" placeholder="e.g. 1234 or WORD" />
        </label>
        <label class="text-xs text-slate-300 space-y-1">
          <span>Item ID To Unlock</span>
          <EntityReferenceCombobox
            v-model="exitEditForm.item_to_unlock"
            :options="itemReferenceOptions"
            placeholder="Select key item reference"
            :enable-search="true"
          />
        </label>
      </div>

      <label class="text-xs text-slate-300 space-y-1 block">
        <div class="flex justify-between items-center">
          <span>Rule To Unlock (Narrative Requirement)</span>
          <span :class="['text-[10px] font-mono', (exitEditForm.rule_to_unlock || '').length > 500 ? 'text-red-500 font-bold' : 'text-emerald-500/40']">
            {{ (exitEditForm.rule_to_unlock || '').length }} / 500
          </span>
        </div>
        <input v-model="exitEditForm.rule_to_unlock" maxlength="500" class="w-full bg-slate-950 border border-white/10 rounded px-2 py-1 text-sm text-white focus:border-emerald-500 outline-none" placeholder="e.g. Protagonist defeats NPC_2" />
      </label>

      <ExitAccessFields
        v-model="exitEditForm.access"
        :npc-options="npcReferenceOptions"
        :from-label="sceneName(routeExitDetails?.from_scene_id)"
        :to-label="sceneName(routeExitDetails?.to_scene_id)"
      />

      <AuthoredChecksField
        v-model="exitEditForm.checks"
        class="border-t border-wb-line pt-4"
        description="Risky ways to get through. A check never opens a lock by itself; its success script can."
        attempt-placeholder="e.g. Slip past the guard"
      />
    </template>

    <DynamicZoneFields v-else v-model="exitEditForm.dynamic_zone" />

    <div class="flex justify-end">
      <button class="px-3 py-2 text-xs font-bold rounded bg-emerald-600 hover:bg-emerald-500 text-white disabled:opacity-50" :disabled="localIsSaving || isSaving || isFormInvalid" @click="saveRouteExit">
        Save Exit
      </button>
    </div>
  </section>
</template>
