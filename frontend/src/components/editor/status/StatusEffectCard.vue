<script setup lang="ts">
import { computed } from 'vue'
import { Clock, Pencil, Trash2 } from 'lucide-vue-next'
import { useEditor } from '@/composables/editor/editorContext'
import type { StatusEffectDef } from '@/types'
import { formatHumanTicks, getAdventureClockContext } from '@/utils/tickDuration'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'

const props = defineProps<{ effect: StatusEffectDef; busy: boolean }>()
const emit = defineEmits<{ edit: []; remove: [] }>()
const editor = useEditor()
const clockCtx = computed(() =>
  getAdventureClockContext((editor.form?.time_system ? editor.form : editor.adventure) as any),
)

const CATEGORY_TONES = new Set(['poison', 'disease', 'ailment', 'need', 'debuff', 'curse'])

const badgeTone = computed<'warn' | 'info' | 'neutral'>(() => {
  const cat = String(props.effect.category || '').toLowerCase()
  if (cat === 'buff') return 'info'
  return CATEGORY_TONES.has(cat) ? 'warn' : 'neutral'
})

const tickSummary = computed(() => {
  const parts: string[] = []
  if (props.effect.tick_interval_ticks) {
    parts.push(`Every ${formatHumanTicks(props.effect.tick_interval_ticks, props.effect.tick_mode, clockCtx.value)}`)
  }
  if (props.effect.duration_ticks != null) {
    parts.push(`Lasts ${formatHumanTicks(props.effect.duration_ticks, props.effect.tick_mode, clockCtx.value)}`)
  } else {
    parts.push('Lasts until cured')
  }
  if ((props.effect.max_stacks ?? 1) > 1) {
    parts.push(`Up to ${props.effect.max_stacks} stacks`)
  }
  return parts.join(' · ')
})
</script>

<template>
  <article class="flex flex-col gap-3 rounded-xl border border-wb-line bg-wb-surface p-4 transition-colors hover:border-wb-line-strong">
    <div class="flex items-start justify-between gap-3">
      <div class="min-w-0 flex-1 space-y-1">
        <button
          type="button"
          class="wb-subheading rounded-md text-left hover:text-wb-accent-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
          @click="emit('edit')"
        >
          {{ effect.name || effect.id }}
        </button>
        <div class="flex flex-wrap items-center gap-1.5">
          <UiBadge :tone="badgeTone" class="capitalize">{{ effect.category || 'debuff' }}</UiBadge>
          <span class="wb-mono text-wb-faint">{{ effect.id }}</span>
        </div>
      </div>
    </div>

    <p v-if="effect.description" class="wb-body line-clamp-2 text-wb-muted">{{ effect.description }}</p>
    <p class="wb-hint flex items-center gap-1.5">
      <Clock class="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{{ tickSummary }}</span>
    </p>

    <div class="mt-auto flex items-center justify-between gap-2 border-t border-wb-line pt-3">
      <span v-if="effect.cure_tags?.length" class="wb-hint truncate">
        Cure tags: {{ effect.cure_tags.join(', ') }}
      </span>
      <span v-else class="wb-hint">No cure tags</span>
      <div class="flex gap-0.5 shrink-0">
        <UiIconButton :icon="Pencil" label="Edit status effect" size="sm" :disabled="busy" @click="emit('edit')" />
        <UiIconButton :icon="Trash2" label="Delete status effect" size="sm" variant="danger" :disabled="busy" @click="emit('remove')" />
      </div>
    </div>
  </article>
</template>
