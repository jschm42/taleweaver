<script setup lang="ts">
import { computed } from 'vue'
import { Check } from 'lucide-vue-next'
import { SKINS, findSkin, type SkinId } from '@/skins/skinRegistry'

/** The designs of the game view, shown as small pictures of the arena they give. */
const model = defineModel<SkinId | null>({ required: true })
defineProps<{ label: string }>()
const chosen = computed(() => (model.value ? findSkin(model.value) : null))
</script>

<template>
  <div class="space-y-3">
    <div class="flex flex-wrap items-baseline gap-x-3">
      <h4 class="text-sm font-semibold text-slate-200">{{ label }}</h4>
      <p v-if="chosen" class="text-xs text-slate-400">{{ chosen.label }}: {{ chosen.description }}</p>
    </div>
    <div role="group" :aria-label="label" class="grid grid-cols-3 gap-2 sm:grid-cols-4 lg:grid-cols-6">
      <button
        v-for="skin in SKINS"
        :key="skin.id"
        type="button"
        :aria-pressed="model === skin.id"
        :aria-label="skin.label"
        class="relative h-20 overflow-hidden rounded-xl border-2 transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300"
        :class="model === skin.id ? 'border-amber-300' : 'border-white/10 hover:border-white/40'"
        @click="model = skin.id"
      >
        <span class="tw-skin tw-duel tw-duel-preview" :data-skin="skin.id" aria-hidden="true">
          <span class="tw-duel-floor" />
          <span class="tw-duel-preview__cards"><i /><i /><i /></span>
          <span class="tw-duel-preview__label">{{ skin.label }}</span>
        </span>
        <span v-if="model === skin.id" class="absolute right-1 top-1 rounded-full bg-amber-300 p-0.5 text-slate-950">
          <Check class="h-3 w-3" aria-hidden="true" />
        </span>
      </button>
    </div>
  </div>
</template>
