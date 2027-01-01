<script setup lang="ts">
import { computed, reactive } from 'vue'
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import { ACTION_GUARD_OPTIONS, type ActionGuardOption } from '@/composables/editor/useItemActionGuardsForm'
import ScriptEditor from '@/components/editor/ScriptEditor.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDisclosure from '@/components/ui/UiDisclosure.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'

/** Per-action condition guards (equip, unequip, use, pickup, drop, transfer) for an item. */
const ef = useEntityFormContext()
const openMap = reactive<Record<string, boolean>>({})

const isEquippable = computed(() => {
  const type = ef.currentItemType
  if (type === 'WEARABLE' || type === 'WEAPON') return true
  const slots = ef.localForm.wearable_slots_input
  return Array.isArray(slots) && slots.length > 0
})

const isUsable = computed(() => ['CONSUMABLE', 'READABLE', 'TIME_SKIP'].includes(ef.currentItemType))

const visibleActions = computed<ActionGuardOption[]>(() =>
  ACTION_GUARD_OPTIONS.filter((opt) => {
    if (ef.actionGuards[opt.action]?.expression?.trim()) return true
    if (opt.action === 'equip' || opt.action === 'unequip') return isEquippable.value
    if (opt.action === 'use') return isUsable.value
    return true
  }),
)

function hasExpression(action: string): boolean {
  return Boolean(ef.getActionGuard(action).expression.trim())
}

function hintFor(opt: ActionGuardOption): string {
  return hasExpression(opt.action) ? 'configured' : 'optional'
}
</script>

<template>
  <div class="space-y-3">
    <div class="space-y-1">
      <p class="wb-label flex items-center gap-2">
        Action guards
        <UiBadge>{{ ef.configuredActionGuardCount }}</UiBadge>
      </p>
      <p class="wb-hint">
        Conditions checked before an action runs. While false, the action is blocked; scripts bypass guards.
      </p>
    </div>

    <div class="divide-y divide-wb-line rounded-xl border border-wb-line">
      <div v-for="opt in visibleActions" :key="opt.action" class="px-3 py-2">
        <UiDisclosure
          :open="Boolean(openMap[opt.action])"
          :label="opt.label"
          :hint="hintFor(opt)"
          @update:open="(val) => (openMap[opt.action] = val)"
        >
          <div v-if="openMap[opt.action]" class="space-y-3 pt-1">
            <p class="wb-hint">{{ opt.hint }}</p>
            <ScriptEditor
              :model-value="ef.getActionGuard(opt.action).expression"
              :label="`${opt.label} guard expression`"
              help-text="Python boolean expression evaluated with tw. Return True to allow the action."
              context="guard_expression"
              :placeholder="opt.placeholder"
              min-height="90px"
              @update:model-value="(val) => ef.setActionGuardField(opt.action, 'expression', val)"
            />
            <UiField label="Failure message" hint="Shown when the guard blocks the action (optional).">
              <UiInput
                :model-value="ef.getActionGuard(opt.action).fail_message"
                maxlength="300"
                placeholder="e.g. The lock will not budge."
                @update:model-value="(val) => ef.setActionGuardField(opt.action, 'fail_message', String(val ?? ''))"
              />
            </UiField>
            <div v-if="hasExpression(opt.action) || ef.getActionGuard(opt.action).fail_message" class="flex justify-end">
              <UiButton size="sm" variant="ghost" @click="ef.clearActionGuard(opt.action)">
                Clear guard
              </UiButton>
            </div>
          </div>
        </UiDisclosure>
      </div>
    </div>
  </div>
</template>
