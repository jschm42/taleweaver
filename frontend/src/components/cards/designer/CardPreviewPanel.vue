<script setup lang="ts">
import { computed } from 'vue'
import type { CardDefinition } from '@/types/cards'
import { evaluateCardBudget } from '@/utils/cardRulesClient'
import CardRulesText from '@/components/cards/CardRulesText.vue'
import CardTile from '@/components/cards/CardTile.vue'
import PowerBadge from '@/components/cards/PowerBadge.vue'
import UiInfoPopover from '@/components/ui/UiInfoPopover.vue'

/** Live card with its power and generated rules text; visible on every designer tab. */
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
          <span class="wb-label">Power</span>
          <UiInfoPopover
            title="Card power"
            text="100 is the typical card of its kind for the same price; below 70 is underpowered, above 130 strong, above 150 overpowered. Might, Endurance, keywords and abilities give points. They are measured against 3 + 3 × Ember cost (+1 for Legendary), plus 2 to 4 for each die the card costs. Overpowered cards are still allowed, but flagged."
          />
        </div>
        <PowerBadge :power="budget.power" verbose />
      </div>
      <p class="wb-hint">{{ budget.used }} of {{ budget.budget }} points for its price</p>
      <p class="wb-hint"><CardRulesText v-if="card.rules_text" :card="card" />
        <template v-else>No keywords or abilities yet.</template>
      </p>
    </div>
  </div>
</template>
