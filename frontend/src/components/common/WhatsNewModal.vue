<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import DOMPurify from 'dompurify'
import { Sparkles, X } from 'lucide-vue-next'
import {
  closeWhatsNew,
  isEntryUnread,
  selectWhatsNewEntry,
  whatsNewState,
} from '@/store/whatsNew'
import { configState } from '@/store/config'
import { renderWhatsNewMarkdown } from '@/utils/whatsNewMarkdown'

const router = useRouter()

const activeEntry = computed(() => {
  const entries = whatsNewState.entries
  if (entries.length === 0) return null
  return entries.find((e) => e.id === whatsNewState.selectedId) ?? entries[0]
})

const renderedBody = computed(() => {
  if (!activeEntry.value) return ''
  const rawHtml = renderWhatsNewMarkdown(activeEntry.value.body)
  return DOMPurify.sanitize(rawHtml, {
    ADD_ATTR: ['target', 'rel', 'data-tw-internal-link'],
  })
})

function handleContentClick(event: MouseEvent): void {
  const target = event.target as HTMLElement | null
  const link = target?.closest('a[data-tw-internal-link]') as HTMLAnchorElement | null
  if (!link) return
  const href = link.getAttribute('href')
  if (!href || !href.startsWith('/') || href.startsWith('//')) return
  event.preventDefault()
  closeWhatsNew()
  void router.push(href)
}

function handleKeydown(event: KeyboardEvent): void {
  if (whatsNewState.isOpen && event.key === 'Escape') {
    closeWhatsNew()
  }
}

onMounted(() => {
  document.addEventListener('keydown', handleKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('keydown', handleKeydown)
})
</script>

<template>
  <Teleport to="body">
    <Transition
      enter-active-class="transition duration-200 ease-out"
      enter-from-class="opacity-0"
      enter-to-class="opacity-100"
      leave-active-class="transition duration-150 ease-in"
      leave-from-class="opacity-100"
      leave-to-class="opacity-0"
    >
      <div
        v-if="whatsNewState.isOpen"
        class="fixed inset-0 z-[950] flex items-center justify-center p-4 bg-[#02060c]/80 backdrop-blur-sm"
        role="dialog"
        aria-modal="true"
        aria-label="What's New in TaleWeaver"
        @click.self="closeWhatsNew"
      >
        <div
          class="w-full max-w-3xl max-h-[86vh] flex flex-col bg-[#0a111c] border border-white/10 rounded-2xl shadow-2xl overflow-hidden relative"
        >
          <div class="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-aether-primary/60 via-purple-500/50 to-aether-primary/60" />

          <!-- Header -->
          <div class="flex items-center justify-between gap-4 px-6 py-5 border-b border-white/10 shrink-0">
            <div class="flex items-center gap-3 min-w-0">
              <div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-aether-primary/10 border border-aether-primary/25 text-aether-primary">
                <Sparkles class="w-5 h-5" />
              </div>
              <div class="min-w-0">
                <div class="flex items-center gap-2">
                  <h2 class="text-xl font-bold text-white font-display tracking-tight">What's New</h2>
                  <span
                    v-if="configState.appVersion"
                    class="rounded-md bg-white/5 border border-white/10 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-slate-300"
                  >
                    v{{ configState.appVersion }}
                  </span>
                </div>
                <p class="text-xs text-slate-400">Latest 5 updates and shortcuts to new features.</p>
              </div>
            </div>
            <button
              type="button"
              class="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white/5 border border-white/10 text-slate-400 hover:text-white hover:bg-white/10 transition-colors"
              aria-label="Close What's New"
              @click="closeWhatsNew"
            >
              <X class="w-4 h-4" />
            </button>
          </div>

          <!-- Body -->
          <div v-if="whatsNewState.entries.length === 0" class="p-8 text-center text-sm text-slate-400">
            No release notes available yet.
          </div>

          <div v-else class="flex-1 min-h-0 grid grid-cols-1 md:grid-cols-[240px_1fr] overflow-hidden">
            <!-- Left list of last 5 entries -->
            <nav
              class="border-b md:border-b-0 md:border-r border-white/10 p-3 space-y-1 overflow-y-auto max-h-44 md:max-h-none bg-black/20"
              aria-label="Recent updates"
            >
              <button
                v-for="entry in whatsNewState.entries"
                :key="entry.id"
                type="button"
                class="w-full text-left rounded-xl px-3 py-2.5 transition-all border"
                :class="
                  activeEntry?.id === entry.id
                    ? 'bg-aether-primary/10 border-aether-primary/35 text-white'
                    : 'bg-transparent border-transparent text-slate-400 hover:bg-white/5 hover:text-slate-200'
                "
                @click="selectWhatsNewEntry(entry.id)"
              >
                <div class="flex items-start justify-between gap-2">
                  <span class="text-xs font-semibold leading-snug line-clamp-2">{{ entry.title }}</span>
                  <span
                    v-if="isEntryUnread(entry.id)"
                    class="mt-1 h-2 w-2 shrink-0 rounded-full bg-aether-primary shadow-[0_0_6px_rgba(78,222,163,0.8)]"
                    aria-label="Unread update"
                  />
                </div>
                <div class="mt-1 flex items-center gap-1.5 text-[10px] text-slate-500">
                  <span v-if="entry.version">v{{ entry.version }}</span>
                  <span v-if="entry.version && entry.date">&middot;</span>
                  <span v-if="entry.date">{{ entry.date }}</span>
                </div>
              </button>
            </nav>

            <!-- Right markdown content -->
            <div class="p-6 overflow-y-auto space-y-4">
              <template v-if="activeEntry">
                <div class="border-b border-white/10 pb-3">
                  <h3 class="text-lg font-bold text-white leading-tight">{{ activeEntry.title }}</h3>
                  <div class="mt-1 flex items-center gap-2 text-xs text-slate-400">
                    <span v-if="activeEntry.version">Version {{ activeEntry.version }}</span>
                    <span v-if="activeEntry.version && activeEntry.date">&middot;</span>
                    <span v-if="activeEntry.date">{{ activeEntry.date }}</span>
                  </div>
                </div>
                <div
                  class="space-y-3"
                  @click="handleContentClick"
                  v-html="renderedBody"
                />
              </template>
            </div>
          </div>

          <!-- Footer -->
          <div class="flex items-center justify-end gap-2 px-6 py-3.5 border-t border-white/10 bg-[#070d16] shrink-0">
            <button
              type="button"
              class="px-5 py-2 rounded-xl bg-aether-primary/15 border border-aether-primary/35 text-xs font-bold uppercase tracking-wider text-aether-primary hover:bg-aether-primary/25 transition-all"
              @click="closeWhatsNew"
            >
              Got it
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
