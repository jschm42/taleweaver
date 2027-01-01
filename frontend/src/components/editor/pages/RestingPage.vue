<script setup lang="ts">
import { computed } from 'vue'
import PageHeader from '@/components/workbench/PageHeader.vue'
import RestEffectsFields from '@/components/editor/resting/RestEffectsFields.vue'
import RestScriptsSection from '@/components/editor/resting/RestScriptsSection.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSection from '@/components/ui/UiSection.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import { useEditor } from '@/composables/editor/editorContext'
import { useTimeSettings } from '@/composables/editor/useTimeSettings'
import { DURATION_MAX, readResting, type RestingConfig } from '@/utils/restSettings'
import { isUnitsSystem } from '@/utils/timeSettings'

/**
 * Resting: whether and how long the player may rest, what a rest restores, and the script that
 * runs after it. Everything but the scripts is saved through the editor's save bar.
 */
const editor = useEditor()
const { form, errors, setConfig } = useTimeSettings()

const resting = computed(() => readResting(form.time_config?.resting))
const isUnits = computed(() => isUnitsSystem(form))

function update(patch: Partial<RestingConfig>): void {
  setConfig('resting', { ...resting.value, ...patch })
}
</script>

<template>
  <div class="space-y-8">
    <PageHeader
      title="Resting"
      description="How the player lets time pass: the /rest command, its limits, and what a rest does to the protagonist."
    />

    <UiNotice v-if="!form.clock_enabled" tone="warn" title="The in-game clock is off">
      <p>Resting and time skips need the clock, so none of this is available to players.</p>
      <UiButton class="mt-3" size="sm" @click="editor.activeTab = 'time'">Open Time & pacing</UiButton>
    </UiNotice>

    <UiToggle
      :model-value="resting.enabled"
      label="Resting"
      description="Off: neither the command nor beds, campfires and other rest items move the clock."
      @update:model-value="(value: boolean) => update({ enabled: value })"
    />

    <template v-if="resting.enabled">
      <UiSection title="Command">
        <UiToggle
          :model-value="resting.command_enabled"
          label="Allow /rest anywhere"
          description="Shows the Rest card and accepts /rest. Off: the player can only rest at items of the type Rest / time skip."
          @update:model-value="(value: boolean) => update({ command_enabled: value })"
        />
        <div v-if="resting.command_enabled" class="grid grid-cols-1 gap-4 sm:max-w-xl sm:grid-cols-2">
          <UiField label="Shortest rest" hint="Empty: no limit." :error="errors.rest_min">
            <UiInput
              :model-value="resting.min_duration"
              :maxlength="DURATION_MAX"
              :placeholder="isUnits ? 'e.g. 1' : 'e.g. 30m'"
              @update:model-value="(value) => update({ min_duration: String(value ?? '') })"
            />
          </UiField>
          <UiField
            label="Longest rest"
            :hint="isUnits ? 'Empty: 24 units.' : 'Empty: 24 hours.'"
            :error="errors.rest_max"
          >
            <UiInput
              :model-value="resting.max_duration"
              :maxlength="DURATION_MAX"
              :placeholder="isUnits ? 'e.g. 12' : 'e.g. 8h'"
              @update:model-value="(value) => update({ max_duration: String(value ?? '') })"
            />
          </UiField>
        </div>
      </UiSection>

      <UiSection
        title="Recovery and status effects"
        description="Applies to every rest. A rest item can have its own values instead."
      >
        <RestEffectsFields
          :model-value="resting.effects"
          :is-units="isUnits"
          @update:model-value="(effects) => update({ effects })"
        />
      </UiSection>

      <RestScriptsSection />
    </template>
  </div>
</template>
