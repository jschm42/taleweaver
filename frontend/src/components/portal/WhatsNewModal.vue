<script setup lang="ts">
import { ref, watch } from 'vue'
import { ChevronDown } from 'lucide-vue-next'
import { WHATS_NEW } from '@/constants/whatsNew'
import { useCompactDock } from '@/composables/useViewport'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiModal from '@/components/ui/UiModal.vue'
import UiNotice from '@/components/ui/UiNotice.vue'

/**
 * Changes that affect existing adventures, newest first (`constants/whatsNew.ts`). Phones show
 * the older notes as headlines that unfold on tap; otherwise the list is many screens long.
 */
const open = defineModel<boolean>('open', { default: false })
const emit = defineEmits<{ close: [] }>()

const compact = useCompactDock()
const newestId = WHATS_NEW[0]?.id ?? ''
const unfoldedIds = ref([newestId])

watch(open, (isOpen) => {
  if (isOpen) unfoldedIds.value = [newestId]
})

function isUnfolded(id: string): boolean {
  return !compact.value || unfoldedIds.value.includes(id)
}

/** Notes fold independently: closing one above the tapped headline would move it out of view. */
function toggle(id: string): void {
  unfoldedIds.value = unfoldedIds.value.includes(id)
    ? unfoldedIds.value.filter((unfolded) => unfolded !== id)
    : [...unfoldedIds.value, id]
}

function close(): void {
  open.value = false
  emit('close')
}
</script>

<template>
  <UiModal v-model:open="open" title="What's new" size="lg" @close="emit('close')">
    <div :class="compact ? 'divide-y divide-wb-line' : 'space-y-6'">
      <article v-for="entry in WHATS_NEW" :key="entry.id" :class="compact ? '' : 'space-y-3'">
        <h3 v-if="compact" class="wb-subheading">
          <button
            type="button"
            class="flex min-h-12 w-full items-center justify-between gap-3 py-2 text-left"
            :aria-expanded="isUnfolded(entry.id)"
            :aria-controls="`whats-new-${entry.id}`"
            @click="toggle(entry.id)"
          >
            <span class="min-w-0">{{ entry.title }}</span>
            <ChevronDown
              :class="['h-5 w-5 shrink-0 text-wb-muted transition-transform', isUnfolded(entry.id) && 'rotate-180']"
              aria-hidden="true"
            />
          </button>
        </h3>
        <header v-else class="flex flex-wrap items-center gap-2">
          <h3 class="wb-subheading">{{ entry.title }}</h3>
          <UiBadge>v{{ entry.version }}</UiBadge>
        </header>
        <div v-show="isUnfolded(entry.id)" :id="`whats-new-${entry.id}`" :class="['space-y-3', compact && 'pb-4']">
          <p>{{ entry.summary }}</p>
          <dl class="space-y-2">
            <div v-for="point in entry.points" :key="point.label">
              <dt class="font-medium text-wb-text">{{ point.label }}</dt>
              <dd>{{ point.text }}</dd>
            </div>
          </dl>
          <UiNotice v-if="entry.action" tone="info">{{ entry.action }}</UiNotice>
        </div>
      </article>
    </div>
    <template #footer>
      <UiButton variant="primary" class="max-sm:min-h-10 max-sm:w-full" @click="close">Got it</UiButton>
    </template>
  </UiModal>
</template>
