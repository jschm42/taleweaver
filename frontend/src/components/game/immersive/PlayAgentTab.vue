<script setup lang="ts">
/**
 * PlayAgentTab — The Play-Agent next to the story tabs on phones, where a floating panel or dock
 * would cover the story: a tab with the status light that opens the controls in the story area,
 * and the main button (Pause/Resume or Next step), so the player can steer while reading.
 */
import { Bot } from 'lucide-vue-next'
import { usePlayAgent, usePlayAgentStatusLabel } from '@/composables/usePlayAgent'
import { usePlayAgentPrimary } from '@/composables/usePlayAgentPrimary'

const open = defineModel<boolean>('open', { required: true })

const { agentPaused, isBusy } = usePlayAgent()
const statusLabel = usePlayAgentStatusLabel()
const { primaryLabel, primaryIcon, primaryDisabled, runPrimary } = usePlayAgentPrimary()
</script>

<template>
  <div class="relative z-30 shrink-0 flex items-center gap-1.5 pt-1 pb-1 pr-1" role="group" aria-label="Play-Agent">
    <button
      type="button"
      class="tw-tab !gap-1.5 !px-2.5"
      :class="{ 'tw-tab--active': open }"
      :aria-expanded="open"
      :aria-label="`Play-Agent: ${statusLabel}`"
      :title="statusLabel"
      @click="open = !open"
    >
      <Bot class="w-4 h-4 shrink-0" />
      <span :class="['tw-agent-dot', { 'is-busy': isBusy, 'is-paused': !isBusy && agentPaused }]"></span>
    </button>
    <button
      type="button"
      class="tw-tab !px-2.5 disabled:opacity-50"
      :disabled="primaryDisabled"
      :aria-label="`${primaryLabel} (Play-Agent)`"
      :title="primaryLabel"
      @click="runPrimary"
    >
      <component :is="primaryIcon" class="w-4 h-4 shrink-0" />
    </button>
  </div>
</template>
