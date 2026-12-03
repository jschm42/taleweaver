<script setup lang="ts">
/** Profile preference: background music on or off (login theme, in-game audio, library previews). */
import { computed, ref } from 'vue'
import { api } from '@/composables/useApi'
import { authState, refreshUser } from '@/store/auth'
import { reducedEffects } from '@/utils/reducedEffects'
import { Music } from 'lucide-vue-next'
import SettingToggle from '@/components/game/settings/SettingToggle.vue'

const emit = defineEmits<{ (e: 'notify', message: string, type: 'success' | 'error'): void }>()

const isSaving = ref(false)

const enabled = computed({
  get: (): boolean => authState.user?.music_enabled !== false,
  set: (value: boolean) => {
    void save(value)
  },
})

async function save(value: boolean): Promise<void> {
  isSaving.value = true
  try {
    await api.updateMyPreferences({ music_enabled: value })
    await refreshUser()
    emit('notify', value ? 'Music switched on.' : 'Music switched off.', 'success')
  } catch (err: unknown) {
    emit('notify', err instanceof Error && err.message ? err.message : 'Failed to save the music setting.', 'error')
  } finally {
    isSaving.value = false
  }
}
</script>

<template>
  <div class="flex flex-col gap-4 rounded-2xl border border-white/10 bg-[#0b1322]/80 p-5 sm:flex-row sm:items-center">
    <div class="flex min-w-0 flex-1 items-start gap-3">
      <div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-400/10 text-violet-300">
        <Music class="h-5 w-5" />
      </div>
      <div class="min-w-0">
        <h4 class="font-display text-lg text-white">Music</h4>
        <p class="text-xs text-slate-400">
          Background music on the login page, in adventures and in the library previews. Voices and combat sounds are not affected.
        </p>
        <p v-if="reducedEffects" class="mt-1 text-xs text-amber-300">
          This server runs with reduced effects, so music stays off regardless of this setting.
        </p>
      </div>
    </div>
    <div class="flex items-center gap-2">
      <SettingToggle v-model="enabled" label="Music" :disabled="isSaving" />
      <i v-if="isSaving" class="ra ra-cycle animate-spin text-violet-300"></i>
    </div>
  </div>
</template>
