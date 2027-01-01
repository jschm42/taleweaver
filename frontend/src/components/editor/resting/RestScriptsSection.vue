<script setup lang="ts">
/** Scripts that run after every rest (trigger on_rest); the same entries as on the Scripts page. */
import { computed } from 'vue'
import { Pencil, Plus, Trash2 } from 'lucide-vue-next'
import ScriptEditor from '@/components/editor/ScriptEditor.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSection from '@/components/ui/UiSection.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import { useEditor } from '@/composables/editor/editorContext'
import { useRestScripts, type RestScript } from '@/composables/editor/useRestScripts'
import { confirmDialog } from '@/composables/useDialogs'

const editor = useEditor()
const rest = useRestScripts()

const targets = computed(() => [
  { value: '', label: 'Every rest' },
  ...editor.itemsOfType('TIME_SKIP').map((item: any) => {
    const id = String(item.id || item.entity_id)
    return { value: id, label: `${item.name || id} (${id})` }
  }),
])

const targetLabel = (script: RestScript): string =>
  targets.value.find(({ value }) => value === (script.target || ''))?.label ?? script.target

async function remove(script: RestScript): Promise<void> {
  const confirmed = await confirmDialog({
    title: 'Delete script?',
    message: `${script.name || script.id} will be removed from the adventure.`,
    confirmLabel: 'Delete',
    danger: true,
  })
  if (confirmed) await rest.remove(script)
}
</script>

<template>
  <UiSection
    title="Script after a rest"
    description="Runs after every rest or time skip, also after an interrupted one. Saved at once and listed on the Scripts page too."
  >
    <ul v-if="rest.scripts.value.length" class="divide-y divide-wb-line rounded-xl border border-wb-line">
      <li v-for="script in rest.scripts.value" :key="script.id" class="flex items-center gap-3 p-3">
        <div class="min-w-0 flex-1">
          <p class="wb-label truncate !text-wb-strong">{{ script.name || script.id }}</p>
          <p class="wb-hint truncate">{{ targetLabel(script) }}</p>
        </div>
        <UiBadge v-if="script.is_active === false">Off</UiBadge>
        <UiIconButton :icon="Pencil" :label="`Edit ${script.name || script.id}`" @click="rest.edit(script)" />
        <UiIconButton :icon="Trash2" variant="danger" :label="`Delete ${script.name || script.id}`" @click="remove(script)" />
      </li>
    </ul>

    <div v-if="rest.draft.value" class="space-y-4 rounded-xl border border-wb-line p-4">
      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <UiField label="Name">
          <UiInput v-model="rest.draft.value.name" :maxlength="100" />
        </UiField>
        <UiField label="Runs after">
          <UiSelect v-model="rest.draft.value.target" :options="targets" />
        </UiField>
      </div>
      <ScriptEditor
        v-model="rest.draft.value.code"
        label="Script"
        help-text="The variable rest tells what happened: minutes, interrupted, is_rewind, item_id and label."
        context="on_rest"
        min-height="200px"
      />
      <UiToggle v-model="rest.draft.value.is_active" label="Active" />
      <div class="flex flex-wrap justify-end gap-2">
        <UiButton variant="ghost" @click="rest.cancel">Cancel</UiButton>
        <UiButton variant="primary" :loading="editor.isSaving" @click="rest.save">Save script</UiButton>
      </div>
    </div>
    <UiButton v-else :icon="Plus" size="sm" @click="rest.create">Add script</UiButton>
  </UiSection>
</template>
