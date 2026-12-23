<script setup lang="ts">
/**
 * Player guide route (/help, /help/:slug). The portal sidebar and footer open it; articles are
 * deep-linked through the route so the browser back button works and a link can be shared.
 */
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, BookOpen } from 'lucide-vue-next'
import HelpCenter from '@/components/help/HelpCenter.vue'
import { portalHelpContexts } from '@/help/helpContext'

const route = useRoute()
const router = useRouter()

const slug = computed(() => (typeof route.params.slug === 'string' ? route.params.slug : null))
const anchor = computed(() => (route.hash ? route.hash.slice(1) : null))
const from = computed(() => (typeof route.query.from === 'string' ? route.query.from : null))
const contexts = computed(() => portalHelpContexts(from.value))

function goBack(): void {
  if (from.value) {
    router.push({ name: 'portal', query: { section: from.value } })
    return
  }
  router.push({ name: 'portal' })
}

function onSelect(topic: string): void {
  router.replace({ name: 'help', params: { slug: topic }, query: route.query })
}
</script>

<template>
  <div class="flex h-full min-h-0 flex-col bg-[#050b14] font-ui text-slate-200">
    <header class="flex shrink-0 items-center gap-3 border-b border-white/10 bg-slate-950/70 px-4 py-3 backdrop-blur-xl sm:px-6">
      <button
        type="button"
        class="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-xs font-bold uppercase tracking-widest text-slate-300 transition-colors hover:border-amber-300/40 hover:text-white"
        @click="goBack"
      >
        <ArrowLeft class="h-4 w-4" aria-hidden="true" />
        Back
      </button>
      <div class="flex min-w-0 items-center gap-2.5">
        <BookOpen class="h-5 w-5 shrink-0 text-amber-300" aria-hidden="true" />
        <h1 class="truncate font-fantasy text-lg font-bold tracking-wider text-white sm:text-xl">Player Guide</h1>
      </div>
    </header>

    <main class="min-h-0 flex-1 overflow-hidden">
      <HelpCenter :initial-slug="slug" :initial-anchor="anchor" :contexts="contexts" @select="onSelect" />
    </main>
  </div>
</template>
