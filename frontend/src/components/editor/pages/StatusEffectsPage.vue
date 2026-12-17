<script setup lang="ts">
import { computed, ref } from 'vue'
import { Activity, Plus } from 'lucide-vue-next'
import StatusEffectCard from '@/components/editor/status/StatusEffectCard.vue'
import StatusEffectEditModal from '@/components/editor/status/StatusEffectEditModal.vue'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmptyState from '@/components/ui/UiEmptyState.vue'
import { useEditor } from '@/composables/editor/editorContext'
import { useStatusEffects } from '@/composables/editor/useStatusEffects'
import { useConfirm } from '@/composables/useDialogs'
import type { StatusEffectDef } from '@/types'

const editor = useEditor()
const confirm = useConfirm()
const list = useStatusEffects(editor)

const dialogOpen = ref(false)
const isNew = ref(false)
const draft = ref<StatusEffectDef>(list.blankEffect())
const takenIds = computed(() => list.effects.value.map((e) => String(e.id || '')))

function openNew(): void {
  isNew.value = true
  draft.value = list.blankEffect()
  dialogOpen.value = true
}

function openEdit(item: StatusEffectDef): void {
  isNew.value = false
  draft.value = list.editableCopy(item)
  dialogOpen.value = true
}

async function save(): Promise<void> {
  if (await list.save(draft.value, isNew.value)) {
    dialogOpen.value = false
  }
}

async function remove(item: StatusEffectDef): Promise<void> {
  const yes = await confirm({
    title: `Delete "${item.name || item.id}"?`,
    message: 'Consumables or scripts referencing this ID will no longer resolve its manifest definition.',
    confirmLabel: 'Delete status effect',
    danger: true,
  })
  if (yes) await list.remove(String(item.id))
}
</script>

<template>
  <div class="space-y-6">
    <PageHeader
      title="Status effects"
      description="Declarative buffs, poisons, ailments and needs ticked automatically by the engine."
    >
      <template #badge>
        <UiBadge>{{ list.effects.value.length }}</UiBadge>
      </template>
      <template #actions>
        <UiButton variant="primary" :icon="Plus" @click="openNew">Add status effect</UiButton>
      </template>
    </PageHeader>

    <UiEmptyState
      v-if="!list.effects.value.length"
      :icon="Activity"
      title="No status effects defined"
      description="Define poisons, diseases, regeneration or buffs once and reference them from consumables and scripts."
    >
      <template #action>
        <UiButton variant="primary" :icon="Plus" @click="openNew">Add the first status effect</UiButton>
      </template>
    </UiEmptyState>

    <div v-else class="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
      <StatusEffectCard
        v-for="item in list.effects.value"
        :key="item.id"
        :effect="item"
        :busy="editor.isSaving"
        @edit="openEdit(item)"
        @remove="remove(item)"
      />
    </div>

    <StatusEffectEditModal
      v-model:open="dialogOpen"
      v-model:effect="draft"
      :is-new="isNew"
      :saving="editor.isSaving"
      :taken-ids="takenIds"
      @save="save"
    />
  </div>
</template>
