<script setup lang="ts">
/** Profile preference: which of the player's own music plays in adventures (a profile or a playlist). */
import { onMounted } from 'vue'
import { ListMusic } from 'lucide-vue-next'
import { MUSIC_MODE_OPTIONS, usePlayerMusicChoice } from '@/composables/usePlayerMusicChoice'
import type { MusicMode } from '@/types/playerMusic'

const emit = defineEmits<{ (e: 'notify', message: string, type: 'success' | 'error'): void }>()

const music = usePlayerMusicChoice()

onMounted(music.load)

async function onChoice(event: Event): Promise<void> {
  if (await music.choose((event.target as HTMLSelectElement).value)) emit('notify', 'Music choice saved.', 'success')
  else emit('notify', music.error.value, 'error')
}

async function onMode(event: Event): Promise<void> {
  if (await music.setMode((event.target as HTMLSelectElement).value as MusicMode)) {
    emit('notify', 'Music mode saved.', 'success')
  } else {
    emit('notify', music.error.value, 'error')
  }
}

const SELECT_CLASS =
  'w-full cursor-pointer rounded-xl border border-white/10 bg-black/40 px-3 py-2 text-sm text-white outline-none focus:border-violet-400/60 disabled:opacity-50'
</script>

<template>
  <div class="flex flex-col gap-4 rounded-2xl border border-white/10 bg-[#0b1322]/80 p-5">
    <div class="flex min-w-0 items-start gap-3">
      <div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-400/10 text-violet-300">
        <ListMusic class="h-5 w-5" />
      </div>
      <div class="min-w-0">
        <h4 class="font-display text-lg text-white">My playlists in adventures</h4>
        <p class="text-xs text-slate-400">
          Play one of your playlists or a profile (a playlist per situation) while you adventure. Manage them under
          <RouterLink :to="{ name: 'music' }" class="text-violet-300 underline-offset-2 hover:underline">My music</RouterLink>.
        </p>
      </div>
    </div>
    <div class="grid gap-3 sm:grid-cols-2">
      <div>
        <label for="profile-music-choice" class="mb-1 block text-xs text-slate-400">Play</label>
        <select
          id="profile-music-choice"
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
      </div>
      <div>
        <label for="profile-music-mode" class="mb-1 block text-xs text-slate-400">When</label>
        <select
          id="profile-music-mode"
          :value="music.mode.value"
          :disabled="music.loading.value || music.saving.value || !music.choices.value"
          :class="SELECT_CLASS"
          @change="onMode"
        >
          <option v-for="option in MUSIC_MODE_OPTIONS" :key="option.value" :value="option.value">
            {{ option.label }}
          </option>
        </select>
      </div>
    </div>
  </div>
</template>
