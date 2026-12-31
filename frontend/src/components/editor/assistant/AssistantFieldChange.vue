<script setup lang="ts">
import { computed, ref } from 'vue'
import { valueText, type FieldChange } from '@/composables/editor/assistant/assistantProposals'
import { diffLines } from '@/utils/lineDiff'

/** Value of one field before and after: a line diff for code and lists, else the two texts. */
const props = defineProps<{ change: FieldChange; hideBefore?: boolean }>()

const LONG_TEXT = 260

const before = computed(() => valueText(props.change.before))
const after = computed(() => valueText(props.change.after))
const isCode = computed(() => /_(script|expression)$|\.script$/.test(props.change.field))
const asDiff = computed(() => !props.hideBefore && (isCode.value || before.value.includes('\n')) && before.value !== '')
const lines = computed(() => (asDiff.value ? diffLines(before.value, after.value) : []))

const expanded = ref(false)
const long = computed(() => Math.max(before.value.length, after.value.length) > LONG_TEXT || lines.value.length > 8)
const clamp = computed(() => (long.value && !expanded.value ? 'max-h-32 overflow-hidden' : ''))
const font = computed(() => (isCode.value ? 'wb-mono' : 'wb-body'))
</script>

<template>
  <div class="space-y-1">
    <div :class="['overflow-hidden rounded-md border border-wb-line bg-wb-surface', clamp]">
      <template v-if="asDiff">
        <p
          v-for="(line, index) in lines"
          :key="index"
          :class="[
            'flex gap-1.5 whitespace-pre-wrap break-words px-2 py-0.5',
            font,
            line.type === 'add' && 'bg-wb-accent-soft text-wb-strong',
            line.type === 'del' && 'bg-wb-danger-soft text-wb-muted',
            line.type === 'same' && 'text-wb-muted',
          ]"
        >
          <span class="w-3 shrink-0 select-none" aria-hidden="true">{{ line.type === 'add' ? '+' : line.type === 'del' ? '−' : ' ' }}</span>
          <span class="min-w-0 break-words"><span v-if="line.type !== 'same'" class="sr-only">{{ line.type === 'add' ? 'Added:' : 'Removed:' }} </span>{{ line.text || ' ' }}</span>
        </p>
      </template>
      <template v-else>
        <p v-if="!hideBefore" class="flex gap-1.5 bg-wb-danger-soft px-2 py-1">
          <span class="wb-hint w-10 shrink-0 pt-0.5">Before</span>
          <span :class="['min-w-0 whitespace-pre-wrap break-words text-wb-muted', font, !before && 'italic']">{{ before || 'empty' }}</span>
        </p>
        <p :class="['flex gap-1.5 px-2 py-1', !hideBefore && 'bg-wb-accent-soft']">
          <span v-if="!hideBefore" class="wb-hint w-10 shrink-0 pt-0.5">After</span>
          <span :class="['min-w-0 whitespace-pre-wrap break-words text-wb-strong', font, !after && 'italic']">{{ after || 'empty' }}</span>
        </p>
      </template>
    </div>
    <button
      v-if="long"
      type="button"
      class="wb-hint rounded-md py-1 underline underline-offset-2 hover:text-wb-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent max-sm:py-2"
      :aria-expanded="expanded"
      @click="expanded = !expanded"
    >
      {{ expanded ? 'Show less' : 'Show all' }}
    </button>
  </div>
</template>
