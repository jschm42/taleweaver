<script setup lang="ts">
import { computed } from 'vue'
import logoUrl from '@/assets/svg/app-logo.svg'
import buzzUrl from '@/assets/buzz/buzz.webp'
import alchemistsFolly from '@/assets/setup/alchemists-folly.webp'
import alderford from '@/assets/setup/alderford.webp'
import echoArchive from '@/assets/setup/echo-archive.webp'
import proxima9 from '@/assets/setup/proxima-9.webp'
import quantumQuest from '@/assets/setup/quantum-quest.webp'
import sledgeAndOrder from '@/assets/setup/sledge-and-order.webp'
import { configState } from '@/store/config'
import { isOpenRouterConnected } from '@/store/openRouter'
import type { WizardStepId } from './wizardPresets'

/** The picture side of the setup assistant: an adventure per page, the logo, and Buzz with a word. */
const props = defineProps<{ step: WizardStepId }>()

const SCENES: Record<WizardStepId, { image: string; adventure: string; line: string }> = {
  welcome: { image: alderford, adventure: 'Alderford', line: "Hi, I'm Buzz! A few choices, then your first adventure begins." },
  openrouter: { image: echoArchive, adventure: 'Echo Archive', line: 'Sign in once and the Game Master can talk. No key to copy!' },
  keys: { image: echoArchive, adventure: 'Echo Archive', line: 'Got a key from a provider? This is where it goes.' },
  llm: { image: alchemistsFolly, adventure: "The Alchemist's Folly", line: 'Pick your storyteller. You can swap it at any time.' },
  visuals: { image: quantumQuest, adventure: 'Quantum Quest', line: 'Pictures are optional. But look at this one!' },
  tts: { image: sledgeAndOrder, adventure: 'Sledge and Order', line: 'Shall the Game Master read aloud? I promise not to interrupt.' },
  done: { image: proxima9, adventure: 'Proxima 9', line: 'All set. See you in the story!' },
}

const scene = computed(() => SCENES[props.step])
const line = computed((): string => {
  if (props.step === 'openrouter' && isOpenRouterConnected.value) return "We're connected! Now choose who tells your stories."
  if (props.step === 'done' && !configState.hasLlmConfig) return 'Nearly there! A text model is still missing.'
  return scene.value.line
})
</script>

<template>
  <aside class="relative overflow-hidden bg-wb-surface">
    <Transition
      enter-active-class="transition-opacity duration-500 motion-reduce:duration-0"
      enter-from-class="opacity-0"
      leave-active-class="transition-opacity duration-500 motion-reduce:duration-0"
      leave-to-class="opacity-0"
    >
      <img :key="scene.image" :src="scene.image" alt="" class="absolute inset-0 h-full w-full object-cover" />
    </Transition>
    <div class="absolute inset-0 bg-gradient-to-t from-wb-canvas/90 via-wb-canvas/10 to-wb-canvas/60" aria-hidden="true" />
    <div class="stage-top absolute inset-x-0 top-0 flex items-start justify-between gap-3 p-3 lg:p-6">
      <p class="flex items-center gap-2 lg:gap-3">
        <img :src="logoUrl" alt="" class="stage-logo h-9 w-auto lg:h-16" />
        <span class="wb-title lg:text-3xl">TaleWeaver</span>
      </p>
      <p class="stage-credit rounded-md bg-wb-canvas/70 px-2 py-0.5 wb-hint !text-wb-body">{{ scene.adventure }}</p>
    </div>
    <div class="stage-buzz absolute inset-x-0 bottom-0 flex items-end gap-2 p-3 lg:gap-4 lg:p-6">
      <img :src="buzzUrl" alt="" class="h-20 w-auto shrink-0 -scale-x-100 lg:h-44" />
      <p class="mb-2 rounded-xl border border-wb-line-strong bg-wb-overlay/95 px-3 py-2 wb-body !text-wb-strong lg:mb-16 lg:px-4 lg:py-3">
        {{ line }}
      </p>
    </div>
  </aside>
</template>

<style scoped>
/* A phone held sideways gets a narrow picture column: Buzz stands below his words. */
@media (max-height: 480px) and (orientation: landscape) {
  .stage-credit {
    display: none;
  }

  .stage-logo {
    height: 2.25rem;
  }

  .stage-buzz {
    flex-direction: column-reverse;
    align-items: flex-start;
    gap: 0.25rem;
    padding: 0.75rem;
  }

  .stage-buzz img {
    height: 5rem;
  }

  .stage-buzz p {
    margin-bottom: 0;
    padding: 0.5rem 0.75rem;
  }
}
</style>
