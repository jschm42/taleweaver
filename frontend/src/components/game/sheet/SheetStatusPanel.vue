<script setup lang="ts">
/**
 * SheetStatusPanel — Active ailments and buffs of the hero.
 */
import { computed } from 'vue'
import type { ActiveStatusEffect } from '@/types'
import { normalizeStatusList } from '@/utils/statusEffects'

const props = defineProps<{
  effects: Array<string | ActiveStatusEffect>
}>()

const normalizedEffects = computed(() => normalizeStatusList(props.effects))
</script>

<template>
  <div class="flex flex-col h-full">
    <!-- No effects: peak condition -->
    <div
      v-if="normalizedEffects.length === 0"
      class="tw-dialog-slot !border-solid flex-grow flex flex-col items-center justify-center p-8 text-center my-auto"
    >
      <div class="w-16 h-16 sm:w-20 sm:h-20 rounded-3xl bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center mb-4 shadow-[0_0_30px_rgba(16,185,129,0.15)]">
        <i class="ra ra-shield text-3xl sm:text-4xl text-emerald-400"></i>
      </div>
      <h4 class="tw-dialog-title text-lg sm:text-xl mb-2">Peak Condition</h4>
      <p class="tw-muted text-xs sm:text-sm max-w-md leading-relaxed">
        Your character is free of any ailments, injuries, curses, or lingering debuffs. All vital systems are functioning normally.
      </p>
      <div class="mt-4 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-500 text-xxs font-bold uppercase tracking-wider flex items-center gap-1.5">
        <span class="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
        Active Condition: Optimal
      </div>
    </div>

    <!-- Active effects -->
    <div v-else class="space-y-3">
      <div class="flex items-center justify-between mb-2">
        <h4 class="tw-panel-title tw-muted">Active Effects</h4>
        <span class="tw-dialog-eyebrow text-xxs font-mono">{{ normalizedEffects.length }} active</span>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3">
        <div
          v-for="effect in normalizedEffects"
          :key="effect.key"
          class="tw-card p-4 border-l-4 flex items-start gap-3.5 shadow-lg"
          :style="{ borderLeftColor: effect.color }"
        >
          <div
            class="w-10 h-10 rounded-xl flex items-center justify-center shrink-0 border"
            :style="{ borderColor: `${effect.color}55`, backgroundColor: `${effect.color}1a`, color: effect.color }"
          >
            <i :class="['ra text-xl', effect.icon]"></i>
          </div>

          <div class="min-w-0 flex-grow">
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-1.5 min-w-0">
                <span class="text-sm font-bold truncate">{{ effect.name }}</span>
                <span
                  v-if="effect.stacks > 1"
                  class="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded bg-slate-800/80 text-slate-100 border border-slate-600/60"
                >
                  x{{ effect.stacks }}
                </span>
              </div>
              <span
                class="text-[9px] font-black uppercase tracking-wider px-1.5 py-0.5 rounded border shrink-0"
                :style="{ borderColor: `${effect.color}66`, backgroundColor: `${effect.color}22`, color: effect.color }"
              >
                {{ effect.categoryLabel }}
              </span>
            </div>

            <p v-if="effect.description" class="tw-muted text-[11px] leading-snug mt-1">
              {{ effect.description }}
            </p>

            <div class="flex flex-wrap items-center gap-2 mt-1.5">
              <span v-if="effect.remainingLabel" class="tw-muted text-[11px] font-mono">
                Remains: {{ effect.remainingLabel }}
              </span>
              <span v-if="effect.tickIntervalLabel" class="tw-muted text-[11px] font-mono">
                Every {{ effect.tickIntervalLabel }}
              </span>
              <span v-if="effect.nextTickLabel" class="tw-muted text-[11px] font-mono">
                Next tick: {{ effect.nextTickLabel }}
              </span>
              <span
                v-if="!effect.remainingLabel && !effect.tickIntervalLabel"
                class="tw-muted text-[11px] italic"
              >
                Currently active
              </span>
            </div>

            <div v-if="effect.statModifierChips.length" class="flex flex-wrap gap-1 mt-2">
              <span
                v-for="chip in effect.statModifierChips"
                :key="chip"
                class="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-900/60 border border-slate-700/60 text-slate-200"
              >
                {{ chip }}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ra { font-family: 'rpgawesome' !important; display: inline-block; line-height: 1; text-align: center; }
</style>
