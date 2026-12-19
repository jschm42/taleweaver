<script setup lang="ts">
import { configState } from '@/store/config'

/** Lobby switches for what is said during a duel and what is spoken aloud. */
const autoTts = defineModel<boolean>('autoTts', { required: true })
const fighterRemarks = defineModel<boolean>('fighterRemarks', { required: true })
const fighterTts = defineModel<boolean>('fighterTts', { required: true })
</script>

<template>
  <fieldset class="space-y-1.5 text-xs text-slate-200">
    <legend class="mb-1 font-semibold text-slate-300">Remarks and speech</legend>
    <label class="flex items-start gap-2 cursor-pointer">
      <input v-model="fighterRemarks" type="checkbox" class="mt-0.5" />
      <span>
        AI remarks from fighter cards
        <span class="block text-slate-400">
          Every fighter gets its own lines, written from its card. Starting the duel takes a little longer.
        </span>
      </span>
    </label>
    <label class="flex items-start gap-2 cursor-pointer">
      <input v-model="autoTts" type="checkbox" class="mt-0.5" />
      <span>Auto-TTS: speak opponent remarks aloud (with emotion tags)</span>
    </label>
    <label
      class="ml-6 flex items-start gap-2"
      :class="autoTts && fighterRemarks ? 'cursor-pointer' : 'opacity-50'"
    >
      <input
        v-model="fighterTts"
        type="checkbox"
        class="mt-0.5"
        :disabled="!autoTts || !fighterRemarks"
      />
      <span>Also speak fighter remarks aloud</span>
    </label>
    <p v-if="!configState.isTtsEnabled" class="text-slate-400">
      Speech (TTS) is currently disabled in Admin console &rarr; Speech.
    </p>
  </fieldset>
</template>
