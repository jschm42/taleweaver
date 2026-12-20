<script setup lang="ts">
import { computed } from 'vue'
import type { CardDefinition } from '@/types/cards'
import { evaluateCardBudget } from '@/utils/cardRulesClient'
import CardRulesText from '@/components/cards/CardRulesText.vue'
import CardTile from '@/components/cards/CardTile.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiInfoPopover from '@/components/ui/UiInfoPopover.vue'

/** Live card with its point budget and generated rules text; visible on every designer tab. */
const props = defineProps<{ card: CardDefinition }>()

const budget = computed(() =>
  evaluateCardBudget({ ...props.card, duration: props.card.duration ?? null }),
)
</script>

<template>
  <div class="space-y-4">
    <CardTile :card="card" size="lg" :interactive="false" class="mx-auto max-w-xs" />
    <div class="rounded-xl border border-wb-line bg-wb-canvas p-3 space-y-2">
      <div class="flex items-center justify-between gap-2">
        <div class="flex items-center gap-1.5">
          <span class="wb-label">Point budget</span>
          <UiInfoPopover
            title="Card point budget"
            text="Budget = 3 + 3 × Ember cost (+1 for Legendary), plus 2 to 4 points for each die the card costs: the rarer its faces, the more. Over-budget cards are still allowed for custom play, but flagged as strong."
          />
        </div>
        <UiBadge :tone="budget.over_budget ? 'warn' : 'accent'">{{ budget.used }} / {{ budget.budget }}</UiBadge>
      </div>
      <p class="wb-hint"><CardRulesText v-if="card.rules_text" :card="card" />
        <template v-else>No keywords or abilities yet.</template>
      </p>
    </div>
  </div>
</template>
