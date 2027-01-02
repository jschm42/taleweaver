<script setup lang="ts">
import { computed } from 'vue'
import { Plus, Trash2 } from 'lucide-vue-next'
import { useEntityFormContext } from '@/composables/editor/entityFormContext'
import { MAX_STACK_PLACES, MAX_STACK_QUANTITY } from '@/composables/editor/useItemStackForm'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiToggle from '@/components/ui/UiToggle.vue'

/** Optional quantity of an item and the scenes, containers and characters that hold more of it. */
const ef = useEntityFormContext()

interface ReferenceEntry {
  id: string
  name?: string
  type?: string
  itemType?: string
  sceneLabel?: string
}

const references = computed(() => (ef.props.referenceOptions || []) as ReferenceEntry[])
const isContainer = (entry: ReferenceEntry) => ['CONTAINER', 'CONTAINER_SWITCH'].includes(entry.itemType || '')
const placeGroups = computed(() =>
  [
    { label: 'Scenes', entries: references.value.filter((entry) => entry.type === 'SCENE') },
    { label: 'Containers', entries: references.value.filter(isContainer) },
    { label: 'Characters', entries: references.value.filter((entry) => entry.type === 'NPC') },
  ].filter((group) => group.entries.length),
)
const isScene = (id: string) => references.value.some((entry) => entry.type === 'SCENE' && entry.id === id)
const isKnown = (id: string) => references.value.some((entry) => entry.id === id)

function toCount(raw: string | number | null, min: number): number {
  const parsed = Math.trunc(Number(raw))
  return Number.isFinite(parsed) ? Math.max(min, Math.min(parsed, MAX_STACK_QUANTITY)) : min
}

function addPlace(): void {
  ef.stackForm.places.push({ at: '', quantity: 1, hidden: false })
}

function removePlace(index: number): void {
  ef.stackForm.places.splice(index, 1)
}
</script>

<template>
  <div class="space-y-4">
    <UiToggle
      :model-value="ef.stackEnabled"
      label="Stack (coins, arrows, potions)"
      description="One item with a quantity. Picking up more adds to the stack, and scripts ask for the quantity by this item's ID."
      @update:model-value="ef.setStackEnabled"
    />

    <div v-if="ef.stackEnabled" class="space-y-4 rounded-xl border border-wb-line p-4">
      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <UiField label="Quantity" hint="How many lie where the item itself is.">
          <UiInput
            type="number"
            min="1"
            :max="MAX_STACK_QUANTITY"
            mono
            :model-value="ef.stackForm.quantity"
            @update:model-value="(val) => (ef.stackForm.quantity = toCount(val, 1))"
          />
        </UiField>
        <UiField label="Carry limit" hint="Most the player can carry, 0 = no limit. The rest stays behind.">
          <UiInput
            type="number"
            min="0"
            :max="MAX_STACK_QUANTITY"
            mono
            :model-value="ef.stackForm.max"
            @update:model-value="(val) => (ef.stackForm.max = toCount(val, 0))"
          />
        </UiField>
      </div>

      <div class="space-y-3">
        <div>
          <p class="wb-label">More places</p>
          <p class="wb-hint">Further scenes, containers and characters that hold some of this item.</p>
        </div>
        <div
          v-for="(place, index) in ef.stackForm.places"
          :key="`place-${index}`"
          class="grid grid-cols-[1fr_auto] items-end gap-3 rounded-xl border border-wb-line p-3 md:grid-cols-[1fr_7rem_auto_auto]"
        >
          <UiField label="Place" class="col-span-2 min-w-0 md:col-span-1">
            <UiSelect v-model="place.at" placeholder="Scene, container or character…">
              <option v-if="place.at && !isKnown(place.at)" :value="place.at">{{ place.at }} (missing)</option>
              <optgroup v-for="group in placeGroups" :key="group.label" :label="group.label">
                <option v-for="entry in group.entries" :key="entry.id" :value="entry.id">
                  {{ entry.name || entry.id }}{{ entry.sceneLabel ? ` (${entry.sceneLabel})` : '' }}
                </option>
              </optgroup>
            </UiSelect>
          </UiField>
          <UiField label="Quantity">
            <UiInput
              type="number"
              min="1"
              :max="MAX_STACK_QUANTITY"
              mono
              :model-value="place.quantity"
              @update:model-value="(val) => (place.quantity = toCount(val, 1))"
            />
          </UiField>
          <UiIconButton class="md:order-last" :icon="Trash2" label="Remove place" variant="danger" @click="removePlace(index)" />
          <UiToggle v-if="isScene(place.at)" v-model="place.hidden" label="Hidden" class="col-span-2 md:col-span-1 md:pb-2" />
        </div>
        <UiButton size="sm" :icon="Plus" :disabled="ef.stackForm.places.length >= MAX_STACK_PLACES" @click="addPlace">
          Add place
        </UiButton>
      </div>
    </div>
  </div>
</template>
