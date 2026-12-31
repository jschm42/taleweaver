<script setup lang="ts">
import { computed } from 'vue'
import type { CheckOdds } from '@/types'
import { checkDetails, checkTitle } from '@/utils/checkLabels'

/** Attribute, level and chance of a risky answer; what counts for and against it on demand. */
const props = defineProps<{ check: CheckOdds; locked?: boolean }>()

const details = computed(() => checkDetails(props.check))
</script>

<template>
  <span class="tw-check">
    <span class="tw-check-line">
      <svg class="tw-check-die" viewBox="0 0 100 100" aria-hidden="true">
        <polygon points="50,4 92,27 92,73 50,96 8,73 8,27" />
      </svg>
      <span>{{ checkTitle(check) }}</span>
      <span v-if="locked" class="tw-check-chance">already tried</span>
      <span v-else class="tw-check-chance">{{ check.chance }} %</span>
    </span>
    <span v-if="!locked" class="tw-check-details">{{ details.join(' · ') }}</span>
  </span>
</template>
