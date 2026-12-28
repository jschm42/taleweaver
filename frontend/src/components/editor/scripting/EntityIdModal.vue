<script setup lang="ts">
/** "Insert ID": finds an id of the adventure by name, id or place and hands it to the script. */
import { computed, nextTick, ref, watch } from 'vue'
import {
  filterScriptEntities,
  SCRIPT_ENTITY_LABELS,
  type ScriptEntity,
  type ScriptEntityType,
} from '@/components/editor/scripting/scriptEntities'
import UiInput from '@/components/ui/UiInput.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'

const MAX_SHOWN = 100

const open = defineModel<boolean>('open', { default: false })
const props = defineProps<{ entities: ScriptEntity[] }>()
const emit = defineEmits<{ select: [id: string] }>()

const query = ref('')
const type = ref<ScriptEntityType | 'ALL'>('ALL')
const active = ref(0)
const list = ref<HTMLElement | null>(null)

const typeOptions = computed(() => {
  const types = (Object.keys(SCRIPT_ENTITY_LABELS) as ScriptEntityType[]).map((value) => ({
    value,
    label: SCRIPT_ENTITY_LABELS[value],
    count: props.entities.filter((entity) => entity.type === value).length,
  }))
  return [{ value: 'ALL' as const, label: 'All' }, ...types.filter((option) => option.count > 0)]
})
const matches = computed(() => filterScriptEntities(props.entities, query.value, type.value))
const shown = computed(() => matches.value.slice(0, MAX_SHOWN))

watch([query, type], () => {
  active.value = 0
})
watch(open, (isOpen) => {
  if (!isOpen) return
  query.value = ''
  type.value = 'ALL'
  active.value = 0
})

function move(step: number): void {
  if (!shown.value.length) return
  active.value = (active.value + step + shown.value.length) % shown.value.length
  void nextTick(() => list.value?.children[active.value]?.scrollIntoView({ block: 'nearest' }))
}

function choose(entity: ScriptEntity | undefined): void {
  if (!entity) return
  open.value = false
  emit('select', entity.id)
}
</script>

<template>
  <UiModal v-model:open="open" title="Insert ID" description="Puts the ID at the cursor, with quotes where the script needs them." size="lg" above-fullscreen>
    <div class="space-y-3">
      <UiInput
        v-model="query"
        type="search"
        placeholder="Search by name, ID or place"
        aria-label="Search IDs"
        role="combobox"
        aria-expanded="true"
        aria-controls="script-entity-list"
        :aria-activedescendant="shown.length ? `script-entity-${active}` : undefined"
        data-autofocus
        @keydown.down.prevent="move(1)"
        @keydown.up.prevent="move(-1)"
        @keydown.enter.prevent="choose(shown[active])"
      />
      <div class="overflow-x-auto">
        <UiSegmented v-model="type" :options="typeOptions" label="Type" />
      </div>
      <ul v-if="shown.length" id="script-entity-list" ref="list" role="listbox" aria-label="IDs" class="max-h-[45vh] overflow-y-auto">
        <li
          v-for="(entity, index) in shown"
          :id="`script-entity-${index}`"
          :key="`${entity.type}-${entity.id}`"
          role="option"
          :aria-selected="index === active"
          :class="['flex cursor-pointer items-baseline gap-3 rounded-md px-3 py-2', index === active && 'bg-wb-raised']"
          @mousemove="active = index"
          @click="choose(entity)"
        >
          <span class="min-w-0 flex-1 truncate">
            <span class="text-wb-strong">{{ entity.name }}</span>
            <span v-if="entity.detail" class="wb-hint ml-2">{{ entity.detail }}</span>
          </span>
          <span class="wb-mono max-w-[50%] truncate text-wb-muted">{{ entity.id }}</span>
        </li>
      </ul>
      <p v-else class="wb-hint py-6 text-center">No ID matches.</p>
      <p v-if="matches.length > shown.length" class="wb-hint">Showing {{ shown.length }} of {{ matches.length }}. Type more to narrow it down.</p>
    </div>
  </UiModal>
</template>
