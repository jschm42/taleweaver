<script setup lang="ts">
import { computed } from 'vue'
import { AUDIO_DEFAULT_VOLUME } from '@/store/audioPreferences'
import SettingCard from './SettingCard.vue'
import SettingToggle from './SettingToggle.vue'

/** One kind of sound with its own switch and volume; the slot holds a note. */
const props = defineProps<{ title: string; description: string; hint: string; volume: number }>()

const muted = defineModel<boolean>('muted', { required: true })
const emit = defineEmits<{ volume: [value: number] }>()

const isOn = computed({
  get: (): boolean => !muted.value,
  set: (value: boolean) => {
    muted.value = !value
  },
})
const percent = computed((): number => Math.round(props.volume * 100))

function onInput(event: Event): void {
  emit('volume', Number((event.target as HTMLInputElement).value) / 100)
}
</script>

<template>
  <SettingCard :title="title" badge="Audio" badge-tone="cyan" :description="description" :hint="hint">
    <template #control>
      <SettingToggle v-model="isOn" :label="title" />
    </template>
    <slot />
    <div class="mt-3 flex items-center gap-3" :class="{ 'opacity-40': !isOn }">
      <input
        type="range"
        min="0"
        max="100"
        step="5"
        :value="percent"
        :disabled="!isOn"
        :aria-label="`${title} volume`"
        class="flex-1 accent-amber-500"
        @input="onInput"
      />
      <span class="w-10 text-right text-xs font-bold tabular-nums text-slate-300">{{ percent }}%</span>
      <button
        type="button"
        :disabled="!isOn || percent === Math.round(AUDIO_DEFAULT_VOLUME * 100)"
        :aria-label="`Reset ${title.toLowerCase()} volume`"
        class="text-[10px] font-bold uppercase tracking-wider text-slate-400 hover:text-white disabled:opacity-30"
        @click="emit('volume', AUDIO_DEFAULT_VOLUME)"
      >
        Reset
      </button>
    </div>
  </SettingCard>
</template>
