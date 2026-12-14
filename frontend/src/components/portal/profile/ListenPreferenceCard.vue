<script setup lang="ts">
/** Profile preference: an empty send in the game means `/listen` (the characters here talk on). */
import { computed, ref } from 'vue'
import { api } from '@/composables/useApi'
import { authState, refreshUser } from '@/store/auth'
import { Ear } from 'lucide-vue-next'
import SettingToggle from '@/components/game/settings/SettingToggle.vue'

const emit = defineEmits<{ (e: 'notify', message: string, type: 'success' | 'error'): void }>()

const isSaving = ref(false)

const enabled = computed({
  get: (): boolean => authState.user?.empty_send_listens !== false,
  set: (value: boolean) => {
    void save(value)
  },
})

async function save(value: boolean): Promise<void> {
  isSaving.value = true
  try {
    await api.updateMyPreferences({ empty_send_listens: value })
    await refreshUser()
    emit('notify', value ? 'Empty send now listens.' : 'Empty send no longer listens.', 'success')
  } catch (err: unknown) {
    emit('notify', err instanceof Error && err.message ? err.message : 'Failed to save the listen setting.', 'error')
  } finally {
    isSaving.value = false
  }
}
</script>

<template>
  <div class="flex flex-col gap-4 rounded-2xl border border-white/10 bg-[#0b1322]/80 p-5 sm:flex-row sm:items-center">
    <div class="flex min-w-0 flex-1 items-start gap-3">
      <div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-sky-400/10 text-sky-300">
        <Ear class="h-5 w-5" />
      </div>
      <div class="min-w-0">
        <h4 class="font-display text-lg text-white">Listen with an empty send</h4>
        <p class="text-xs text-slate-400">
          When the input is empty and characters here can talk, the send button turns into a listen button and sends /listen.
          The Enter key never does this, so no time passes by accident.
        </p>
      </div>
    </div>
    <div class="flex items-center gap-2">
      <SettingToggle v-model="enabled" label="Listen with an empty send" :disabled="isSaving" />
      <i v-if="isSaving" class="ra ra-cycle animate-spin text-sky-300"></i>
    </div>
  </div>
</template>
