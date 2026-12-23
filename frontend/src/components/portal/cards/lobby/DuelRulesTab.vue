<script setup lang="ts">
import { computed } from 'vue'
import DOMPurify from 'dompurify'
import rulesMarkdown from '@/content/taleclash_rules.md?raw'
import { renderMarkdown } from '@/utils/markdown'

const html = computed(() => DOMPurify.sanitize(renderMarkdown(rulesMarkdown).html))
</script>

<template>
  <article
    class="tw-md rounded-3xl border border-white/10 bg-slate-900/70 p-6 sm:p-8"
    v-html="html"
  />
</template>
