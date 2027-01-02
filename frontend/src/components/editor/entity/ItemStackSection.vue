<script setup lang="ts">
import { computed } from 'vue'
import { useEditor } from '@/composables/editor/editorContext'
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import { MAX_STACK_QUANTITY, toStackCount } from '@/composables/editor/useItemStackForm'
import { stackSpots, type StackEntity } from '@/components/editor/items/heldStacks'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiToggle from '@/components/ui/UiToggle.vue'

/** Optional quantity of an item, and where its pieces lie (set on the scenes, containers and characters). */
const ef = useEntityFormContext()
const editor = useEditor()

interface ReferenceEntry {
  id: string
  name?: string
  type?: string
}

const KIND_LABELS: Record<string, string> = { SCENE: 'Scene', NPC: 'Character', OBJECT: 'Container' }

const spots = computed(() => {
  if (ef.props.isCreateEntityMode) return []
  const references = (ef.props.referenceOptions || []) as ReferenceEntry[]
  return stackSpots(ef.entityId, (editor.debugData?.entities_all ?? []) as StackEntity[]).map((spot, index) => {
    const holder = references.find((entry) => entry.id.toUpperCase() === spot.holderId.toUpperCase())
    const notes = [KIND_LABELS[holder?.type ?? ''] ?? '', index === 0 ? 'the item starts here' : '', spot.hidden ? 'hidden' : '']
    return {
      ...spot,
      key: `${index}-${spot.holderId}`,
      name: holder?.name || (spot.holderId ? `${spot.holderId} (missing)` : 'Not in a scene, container or with a character'),
      note: notes.filter(Boolean).join(' · '),
      route: holder ? routeTo(holder) : null,
    }
  })
})
const total = computed(() => spots.value.reduce((sum, spot) => sum + spot.quantity, 0))

function routeTo(holder: ReferenceEntry) {
  const params = { adventureId: editor.adventureId }
  if (holder.type === 'SCENE') return { name: 'adventure-editor-scene', params: { ...params, sceneId: holder.id } }
  return {
    name: 'adventure-editor-entity',
    params: { ...params, entityId: holder.id },
    query: holder.type === 'NPC' ? { panel: 'inventory' } : {},
  }
}
</script>

<template>
  <div class="space-y-6">
    <UiToggle
      :model-value="ef.stackEnabled"
      label="Stack (coins, arrows, potions)"
      description="One item with a quantity. Picking up more adds to the stack, and scripts ask for the quantity by this item's ID."
      @update:model-value="ef.setStackEnabled"
    />

    <template v-if="ef.stackEnabled">
      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <UiField label="Starting quantity" hint="How many there are where the item itself starts.">
          <UiInput
            type="number"
            min="1"
            :max="MAX_STACK_QUANTITY"
            mono
            :model-value="ef.stackForm.quantity"
            @update:model-value="(val) => (ef.stackForm.quantity = toStackCount(val, 1))"
          />
        </UiField>
        <UiField label="Carry limit" hint="Most the player can carry, 0 = no limit. The rest stays behind.">
          <UiInput
            type="number"
            min="0"
            :max="MAX_STACK_QUANTITY"
            mono
            :model-value="ef.stackForm.max"
            @update:model-value="(val) => (ef.stackForm.max = toStackCount(val, 0))"
          />
        </UiField>
      </div>

      <div class="space-y-2">
        <p class="wb-label">Where it lies{{ spots.length > 1 ? ` (${total} in total)` : '' }}</p>
        <p class="wb-hint">Put more of it into a scene, a container or a character's inventory under "Stacks" on their own page.</p>
        <ul v-if="spots.length" class="divide-y divide-wb-line rounded-xl border border-wb-line">
          <li v-for="spot in spots" :key="spot.key" class="flex items-center justify-between gap-3 px-3 py-2">
            <div class="min-w-0">
              <RouterLink v-if="spot.route" :to="spot.route" class="wb-body !text-wb-accent-text underline-offset-2 hover:underline">
                {{ spot.name }}
              </RouterLink>
              <p v-else class="wb-body">{{ spot.name }}</p>
              <p v-if="spot.note" class="wb-hint">{{ spot.note }}</p>
            </div>
            <span class="wb-mono shrink-0">×{{ spot.quantity }}</span>
          </li>
        </ul>
      </div>
    </template>
  </div>
</template>
