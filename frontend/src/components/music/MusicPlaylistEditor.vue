<script setup lang="ts">
/** The ordered playlist of one situation: add tracks from the library, reorder, remove. */
import { computed, ref } from 'vue'
import { ArrowDown, ArrowUp, Plus, X } from 'lucide-vue-next'
import type { MusicTrack } from '@/types/playerMusic'
import UiButton from '@/components/ui/UiButton.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiSelect from '@/components/ui/UiSelect.vue'

const ids = defineModel<string[]>({ required: true })
const props = defineProps<{ label: string; hint: string; empty: string; tracks: MusicTrack[] }>()

const picked = ref<string | number | null>('')
const byId = computed(() => new Map(props.tracks.map((track) => [track.id, track])))
const entries = computed(() => ids.value.map((id) => byId.value.get(id)).filter((t): t is MusicTrack => Boolean(t)))
const options = computed(() =>
  props.tracks.filter((track) => !ids.value.includes(track.id)).map((track) => ({ value: track.id, label: track.title })),
)

function add(): void {
  if (!picked.value) return
  ids.value = [...ids.value, String(picked.value)]
  picked.value = ''
}

function move(index: number, step: number): void {
  const next = [...ids.value]
  const [item] = next.splice(index, 1)
  next.splice(index + step, 0, item)
  ids.value = next
}

function remove(id: string): void {
  ids.value = ids.value.filter((entry) => entry !== id)
}
</script>

<template>
  <div class="space-y-3">
    <div>
      <h3 class="wb-subheading">{{ props.label }}</h3>
      <p class="wb-hint">{{ props.hint }}</p>
    </div>
    <ol v-if="entries.length" class="divide-y divide-wb-line rounded-md border border-wb-line">
      <li v-for="(track, index) in entries" :key="track.id" class="flex items-center gap-2 px-3 py-2">
        <span class="wb-hint w-6 text-right">{{ index + 1 }}</span>
        <span class="wb-body min-w-0 flex-1 truncate">
          {{ track.title }}<span v-if="track.artist" class="text-wb-muted"> · {{ track.artist }}</span>
        </span>
        <UiIconButton :icon="ArrowUp" label="Move up" size="sm" :disabled="index === 0" @click="move(index, -1)" />
        <UiIconButton
          :icon="ArrowDown"
          label="Move down"
          size="sm"
          :disabled="index === entries.length - 1"
          @click="move(index, 1)"
        />
        <UiIconButton :icon="X" :label="`Remove ${track.title}`" size="sm" variant="danger" @click="remove(track.id)" />
      </li>
    </ol>
    <p v-else class="wb-hint">{{ props.empty }}</p>
    <div v-if="options.length" class="flex flex-wrap gap-2">
      <UiSelect
        v-model="picked"
        :options="options"
        placeholder="Choose a track"
        size="sm"
        class="w-full sm:w-72"
        :aria-label="`Add a track to ${props.label}`"
      />
      <UiButton size="sm" :icon="Plus" :disabled="!picked" @click="add">Add</UiButton>
    </div>
  </div>
</template>
