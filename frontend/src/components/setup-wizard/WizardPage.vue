<script setup lang="ts">
import UiNotice from '@/components/ui/UiNotice.vue'

/** Frame of one setup page: heading, one or two sentences, content and the page's error. */
withDefaults(defineProps<{ title: string; error?: string }>(), { error: '' })
</script>

<template>
  <section class="space-y-5">
    <header class="space-y-1.5">
      <h3 class="wb-title">{{ title }}</h3>
      <p class="wb-body"><slot name="intro" /></p>
    </header>
    <slot />
    <UiNotice v-if="error" tone="danger">{{ error }}</UiNotice>
  </section>
</template>
