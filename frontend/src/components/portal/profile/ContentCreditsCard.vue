<script setup lang="ts">
/** Profile preference: copyright notice and license that new content starts with. */
import { computed, reactive, ref, watch } from 'vue'
import { api } from '@/composables/useApi'
import { authState, refreshUser } from '@/store/auth'
import { isLicenseUrl, LICENSE_NAMES, licenseUrlFor } from '@/utils/licensePresets'

const emit = defineEmits<{ (e: 'notify', message: string, type: 'success' | 'error'): void }>()

const EMPTY = { copyright: '', license: '', license_url: '' }
const INPUT_CLASS =
  'w-full rounded-xl border border-white/10 bg-black/40 px-3 py-2 text-sm text-white outline-none placeholder:text-slate-600 focus:border-violet-400/60'

const form = reactive({ ...EMPTY, ...authState.user?.content_credits })
const isSaving = ref(false)

const stored = computed(() => ({ ...EMPTY, ...authState.user?.content_credits }))
const isDirty = computed(
  () =>
    form.copyright.trim() !== stored.value.copyright ||
    form.license.trim() !== stored.value.license ||
    form.license_url.trim() !== stored.value.license_url,
)
const urlValid = computed(() => isLicenseUrl(form.license_url))

// Only when the values really change: the other profile cards reload the user as well.
watch(
  () => JSON.stringify(stored.value),
  () => Object.assign(form, stored.value),
)

function onLicenseInput(): void {
  form.license_url = licenseUrlFor(form.license, form.license_url)
}

async function save(): Promise<void> {
  if (!urlValid.value || !isDirty.value) return
  isSaving.value = true
  try {
    await api.updateMyPreferences({ content_credits: { ...form } })
    await refreshUser()
    emit('notify', 'Default credits saved.', 'success')
  } catch (err: unknown) {
    emit('notify', err instanceof Error && err.message ? err.message : 'Failed to save default credits.', 'error')
  } finally {
    isSaving.value = false
  }
}
</script>

<template>
  <form class="space-y-4 rounded-2xl border border-white/10 bg-[#0b1322]/80 p-5" @submit.prevent="save">
    <div class="flex min-w-0 items-start gap-3">
      <div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-400/10 text-violet-300">
        <i class="ra ra-quill-ink text-lg"></i>
      </div>
      <div class="min-w-0">
        <h4 class="font-display text-lg text-white">Copyright and license</h4>
        <p class="text-xs text-slate-400">
          Filled in for new content you create or generate, such as cards and adventures. Existing content stays as it is.
        </p>
      </div>
    </div>
    <div class="grid gap-3 sm:grid-cols-2">
      <label class="space-y-1 sm:col-span-2">
        <span class="text-xs text-slate-300">Copyright notice</span>
        <input
          v-model="form.copyright"
          type="text"
          maxlength="100"
          :disabled="isSaving"
          :class="INPUT_CLASS"
          placeholder="e.g. © 2026 Your Name"
        />
      </label>
      <label class="space-y-1">
        <span class="text-xs text-slate-300">License</span>
        <input
          v-model="form.license"
          type="text"
          list="profile-license-names"
          maxlength="100"
          :disabled="isSaving"
          :class="INPUT_CLASS"
          placeholder="e.g. CC BY 4.0"
          @input="onLicenseInput"
        />
        <datalist id="profile-license-names">
          <option v-for="name in LICENSE_NAMES" :key="name" :value="name" />
        </datalist>
      </label>
      <label class="space-y-1">
        <span class="text-xs text-slate-300">License URL</span>
        <input
          v-model="form.license_url"
          type="text"
          inputmode="url"
          maxlength="500"
          :disabled="isSaving"
          :class="INPUT_CLASS"
          :aria-invalid="!urlValid"
          placeholder="https://..."
        />
        <span v-if="!urlValid" class="block text-xs text-rose-300" role="alert">
          Enter a web address starting with http:// or https://.
        </span>
      </label>
    </div>
    <div class="flex justify-end">
      <button
        type="submit"
        :disabled="isSaving || !isDirty || !urlValid"
        class="rounded-lg border border-violet-400/40 bg-violet-500/15 px-4 py-2 text-xs font-bold text-violet-200 transition-all hover:bg-violet-500/25 disabled:cursor-not-allowed disabled:opacity-40"
      >
        {{ isSaving ? 'Saving...' : 'Save' }}
      </button>
    </div>
  </form>
</template>
