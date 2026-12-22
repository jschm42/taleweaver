<script setup lang="ts">
import { Music, Volume2, VolumeX } from 'lucide-vue-next'
import { audioService } from '@/services/audioService'
import { audioMuted, sfxMuted } from '@/store/audioPreferences'
import { musicDisabled } from '@/store/musicPolicy'

/** Separate switches for music and sound effects in the header of a fight or duel. */
function toggleMusic(): void {
  audioMuted.value = !audioMuted.value
  if (!audioMuted.value) audioService.unlock()
}

function toggleSfx(): void {
  sfxMuted.value = !sfxMuted.value
  if (!sfxMuted.value) audioService.unlock()
}
</script>

<template>
  <!-- Without music (profile, reduced effects) its switch would do nothing. -->
  <button
    v-if="!musicDisabled"
    type="button"
    class="tw-dialog-icon-button tw-combat-toggle h-7 w-7"
    :title="audioMuted ? 'Switch music on' : 'Switch music off'"
    aria-label="Music"
    :aria-pressed="!audioMuted"
    @click="toggleMusic"
  >
    <span class="relative inline-flex" :class="audioMuted ? 'text-rose-400' : 'text-emerald-400'">
      <Music class="h-3.5 w-3.5" />
      <span
        v-if="audioMuted"
        class="absolute left-1/2 top-1/2 h-px w-[18px] -translate-x-1/2 -translate-y-1/2 rotate-45 bg-current"
        aria-hidden="true"
      />
    </span>
  </button>
  <button
    type="button"
    class="tw-dialog-icon-button tw-combat-toggle h-7 w-7"
    :title="sfxMuted ? 'Switch sound effects on' : 'Switch sound effects off'"
    aria-label="Sound effects"
    :aria-pressed="!sfxMuted"
    @click="toggleSfx"
  >
    <VolumeX v-if="sfxMuted" class="h-3.5 w-3.5 text-rose-400" />
    <Volume2 v-else class="h-3.5 w-3.5 text-emerald-400" />
  </button>
</template>
