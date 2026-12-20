<script setup lang="ts">
/** In-game choice of the player's own music (a profile or a playlist) and how it mixes in. Saves at once. */
import { onMounted } from 'vue'
import { MUSIC_MODE_OPTIONS, usePlayerMusicChoice } from '@/composables/usePlayerMusicChoice'
import type { MusicMode } from '@/types/playerMusic'
import SettingCard from './SettingCard.vue'

const music = usePlayerMusicChoice()

onMounted(music.load)

function onChoice(event: Event): void {
  void music.choose((event.target as HTMLSelectElement).value)
}

function onMode(event: Event): void {
  void music.setMode((event.target as HTMLSelectElement).value as MusicMode)
}

const SELECT_CLASS =
  'w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-xs text-slate-100 focus:border-amber-400/60 focus:outline-none disabled:opacity-50'
</script>

<template>
  <SettingCard
    title="My Music"
    badge="Music"
    badge-tone="amber"
    description="Your own playlists from 'My music': a profile (a playlist per situation) or a single playlist."
    hint="Applies immediately to all your adventures. Music an adventure script starts on purpose still wins."
  >
    <div class="mt-3 grid gap-2 sm:grid-cols-2">
      <label class="flex flex-col gap-1 text-[11px] font-bold uppercase tracking-wider text-slate-400">
        Play
        <select
          :value="music.current.value"
          :disabled="music.loading.value || music.saving.value || !music.choices.value"
          :class="SELECT_CLASS"
          @change="onChoice"
        >
          <option value="">Nothing of my own</option>
          <option v-for="option in music.options.value" :key="option.value" :value="option.value">
            {{ option.label }}
          </option>
        </select>
      </label>
      <label class="flex flex-col gap-1 text-[11px] font-bold uppercase tracking-wider text-slate-400">
        When
        <select
          :value="music.mode.value"
          :disabled="music.loading.value || music.saving.value || !music.choices.value"
          :class="SELECT_CLASS"
          @change="onMode"
        >
          <option v-for="option in MUSIC_MODE_OPTIONS" :key="option.value" :value="option.value">
            {{ option.label }}
          </option>
        </select>
      </label>
    </div>
    <p v-if="music.error.value" class="mt-2 text-xs text-rose-300">{{ music.error.value }}</p>
    <p v-else-if="music.choices.value && !music.options.value.length" class="mt-2 text-xs text-slate-400">
      You have no playlists yet. Create them under "My music" in the portal.
    </p>
  </SettingCard>
</template>
