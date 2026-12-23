<script setup lang="ts">
/**
 * SettingsSection — a titled group of setting cards inside a settings tab.
 * Keeps the Sound tab (Text to Speech / Music) readable as it grows.
 */
import type { Component } from 'vue'

const props = defineProps<{
  title: string
  description?: string
  icon?: Component
}>()
</script>

<template>
  <section class="flex flex-col gap-4" :aria-label="props.title">
    <header class="flex items-start gap-3 border-b border-white/10 pb-2">
      <span
        v-if="props.icon"
        class="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-amber-500/40 bg-amber-500/15"
        aria-hidden="true"
      >
        <component :is="props.icon" class="h-4 w-4 text-amber-400" />
      </span>
      <div class="min-w-0">
        <h3 class="font-display text-sm font-black uppercase tracking-widest text-slate-100">{{ props.title }}</h3>
        <p v-if="props.description" class="mt-0.5 text-[11px] leading-relaxed text-slate-400">{{ props.description }}</p>
      </div>
    </header>
    <slot />
  </section>
</template>
