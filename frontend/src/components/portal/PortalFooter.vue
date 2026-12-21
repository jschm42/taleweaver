<script setup lang="ts">
import { configState } from '@/store/config'

defineEmits<{ about: [] }>()
</script>

<template>
  <footer class="mt-auto py-8 border-t border-white/5 text-center space-y-3">
    <p class="text-sm text-slate-300">
      TaleWeaver uses an AI Game Master. Stories, images, voices and music may be AI-generated.
      <button
        type="button"
        class="underline underline-offset-2 text-aether-primary hover:text-white rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-aether-primary"
        @click="$emit('about')"
      >
        About AI content
      </button>
    </p>
    <p class="text-xs text-slate-400">
      © 2026 Jean Schmitz • Released under MIT License • TaleWeaver v{{ configState.appVersion }}
    </p>
  </footer>
</template>
