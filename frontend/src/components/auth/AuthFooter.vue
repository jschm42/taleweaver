<script setup lang="ts">
/** Footer of the login and register pages: the AI notice for the background pictures, copyright. */
import { ref } from 'vue'
import AboutModal from '@/components/portal/AboutModal.vue'

const showAbout = ref(false)
</script>

<template>
  <footer class="mt-12 space-y-2 rounded-xl bg-black/50 px-4 py-3 text-center">
    <p class="text-sm text-slate-200">
      The background images are AI-generated.
      <button
        type="button"
        class="rounded text-aether-primary underline underline-offset-2 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-aether-primary"
        @click="showAbout = true"
      >
        About AI content
      </button>
    </p>
    <p class="text-xs text-slate-300">© 2026 Jean Schmitz • Released under MIT License</p>
    <AboutModal :is-open="showAbout" @close="showAbout = false" />
  </footer>
</template>
