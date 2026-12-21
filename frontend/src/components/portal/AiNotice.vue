<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import { Sparkles } from 'lucide-vue-next'
import AboutModal from '@/components/portal/AboutModal.vue'
import UiButton from '@/components/ui/UiButton.vue'

/** Tells a player, before the first game opens, that they play with an AI. */
defineEmits<{ confirm: []; back: [] }>()

const showAbout = ref(false)
const heading = ref<HTMLElement | null>(null)

onMounted(async () => {
  await nextTick()
  heading.value?.focus()
})
</script>

<template>
  <div class="h-full overflow-y-auto bg-wb-canvas font-wb">
    <div class="flex min-h-full items-center justify-center p-4 sm:p-6">
      <section
        class="w-full max-w-lg space-y-5 rounded-xl border border-wb-line bg-wb-surface p-6 sm:p-8"
        aria-labelledby="ai-notice-title"
      >
        <Sparkles class="h-8 w-8 text-wb-ai-text" aria-hidden="true" />
        <h1 id="ai-notice-title" ref="heading" tabindex="-1" class="wb-title focus:outline-none">
          The Game Master is an AI
        </h1>
        <div class="wb-body space-y-3">
          <p>You are about to play with an artificial intelligence, not with a human Game Master.</p>
          <p>
            The story and what the characters say are written by AI. Images, voices and music may
            be AI-generated too.
          </p>
        </div>
        <div class="flex flex-wrap items-center gap-2 pt-1">
          <UiButton variant="primary" @click="$emit('confirm')">Got it, start playing</UiButton>
          <UiButton @click="$emit('back')">Back</UiButton>
          <UiButton variant="ghost" @click="showAbout = true">Learn more</UiButton>
        </div>
      </section>
    </div>
    <AboutModal :is-open="showAbout" @close="showAbout = false" />
  </div>
</template>
