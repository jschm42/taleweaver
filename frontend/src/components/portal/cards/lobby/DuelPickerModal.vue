<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Check, Layers, Shuffle, UserRound } from 'lucide-vue-next'
import UiModal from '@/components/ui/UiModal.vue'

export interface DuelPickerItem {
  id: string
  title: string
  subtitle?: string
  image?: string | null
  badge?: string
}

/** Picture tiles to choose a character or a deck from. */
const open = defineModel<boolean>('open', { required: true })

const props = defineProps<{
  title: string
  kind: 'character' | 'deck'
  items: DuelPickerItem[]
  selected: string
}>()

const emit = defineEmits<{ pick: [id: string] }>()

const SEARCH_FROM = 9
const search = ref('')
const visible = computed(() => {
  const needle = search.value.trim().toLowerCase()
  if (!needle) return props.items
  return props.items.filter((item) => `${item.title} ${item.subtitle ?? ''}`.toLowerCase().includes(needle))
})

function iconOf(item: DuelPickerItem): typeof UserRound {
  if (props.kind === 'character') return UserRound
  return item.id ? Layers : Shuffle
}

watch(open, () => {
  search.value = ''
})

function pick(id: string): void {
  emit('pick', id)
  open.value = false
}
</script>

<template>
  <UiModal v-model:open="open" :title="title" size="xl">
    <div class="space-y-4">
      <input
        v-if="items.length >= SEARCH_FROM"
        v-model="search"
        type="search"
        :aria-label="`Search: ${title}`"
        placeholder="Search"
        class="w-full rounded-lg border border-white/15 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-amber-300 focus:outline-none"
      />
      <ul class="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
        <li v-for="item in visible" :key="item.id">
          <button
            type="button"
            class="group relative block aspect-[2/3] w-full overflow-hidden rounded-2xl border-2 bg-slate-900 text-left transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300"
            :class="item.id === selected ? 'border-amber-300' : 'border-white/10 hover:border-white/40'"
            :aria-pressed="item.id === selected"
            @click="pick(item.id)"
          >
            <img
              v-if="item.image"
              :src="item.image"
              alt=""
              loading="lazy"
              class="h-full w-full object-cover object-top transition-transform duration-500 group-hover:scale-105 motion-reduce:transition-none"
            />
            <span v-else class="flex h-full w-full items-center justify-center pb-12 text-slate-600">
              <component :is="iconOf(item)" class="h-14 w-14" aria-hidden="true" />
            </span>
            <span class="absolute inset-x-0 bottom-0 bg-gradient-to-t from-slate-950 via-slate-950/85 to-transparent p-3 pt-12">
              <span class="line-clamp-2 text-sm font-bold leading-tight text-white">{{ item.title }}</span>
              <span v-if="item.subtitle" class="mt-0.5 line-clamp-2 text-xs text-slate-300">{{ item.subtitle }}</span>
            </span>
            <span
              v-if="item.badge"
              class="absolute left-2 top-2 rounded-full bg-slate-950/80 px-2 py-1 text-xs font-semibold text-slate-200"
            >
              {{ item.badge }}
            </span>
            <span v-if="item.id === selected" class="absolute right-2 top-2 rounded-full bg-amber-300 p-1 text-slate-950">
              <Check class="h-4 w-4" aria-hidden="true" />
            </span>
          </button>
        </li>
      </ul>
      <p v-if="!visible.length" class="py-8 text-center text-sm text-slate-400">Nothing matches your search.</p>
    </div>
  </UiModal>
</template>
