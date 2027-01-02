<script setup lang="ts">
import { computed } from 'vue'
import { CircleCheck, CircleX, Loader2 } from 'lucide-vue-next'
import { routeMissed, testService } from '@/services/testService'

const props = defineProps<{ testKey: string }>()

const result = computed(() => testService.testResults.value[props.testKey])
</script>

<template>
  <div v-if="result" class="space-y-2">
    <p v-if="result.status === 'loading'" class="flex items-center gap-2 wb-hint">
      <Loader2 class="w-4 h-4 animate-spin" /> {{ result.message }}
    </p>
    <p v-else :class="result.status === 'success' ? 'wb-label !text-wb-accent-text' : 'wb-label !text-wb-danger-text'">
      {{ result.message }}
    </p>
    <ul v-if="result.status !== 'loading' && result.checks?.length" class="space-y-1">
      <li v-for="check in result.checks" :key="check.id" class="flex items-start gap-2 wb-hint">
        <CircleCheck v-if="check.passed" class="mt-0.5 h-4 w-4 shrink-0 text-wb-accent-text" aria-label="Passed" />
        <CircleX v-else class="mt-0.5 h-4 w-4 shrink-0 text-wb-danger-text" aria-label="Failed" />
        <span>{{ check.label }}<template v-if="check.detail"> · {{ check.detail }}</template></span>
      </li>
    </ul>
    <p v-if="result.status !== 'loading' && result.speed" class="wb-hint">{{ result.speed.note }}</p>
    <p
      v-if="result.status !== 'loading' && result.routing?.note"
      :class="routeMissed(result.routing) ? 'wb-label !text-wb-warn-text' : 'wb-hint'"
    >
      {{ result.routing.note }}
    </p>
    <img
      v-if="result.image_url"
      :src="result.image_url"
      alt="Test image"
      class="h-40 w-40 rounded-xl border border-wb-line object-cover"
    />
  </div>
</template>
