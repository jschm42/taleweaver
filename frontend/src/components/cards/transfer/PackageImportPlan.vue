<script setup lang="ts">
import { computed } from 'vue'
import { ImageOff } from 'lucide-vue-next'
import type { ImportAction, ImportChoice, ImportDecisions, ImportPlan } from '@/types/cardPackages'
import { actionOptions, changesCollection, statusLabel } from '@/utils/cardPackages'
import PackageCoreCards from '@/components/cards/transfer/PackageCoreCards.vue'
import UiBadge, { type BadgeTone } from '@/components/ui/UiBadge.vue'
import UiNotice from '@/components/ui/UiNotice.vue'
import UiSelect from '@/components/ui/UiSelect.vue'

/** What an import would do, with a choice where the player already has another version. */
const decisions = defineModel<ImportDecisions>('decisions', { required: true })

const props = defineProps<{ plan: ImportPlan; disabled: boolean }>()

const TONES: Record<ImportChoice['status'], BadgeTone> = {
  new: 'accent',
  same: 'neutral',
  update: 'info',
  conflict: 'warn',
}

const info = computed(() => props.plan.package)
const nothingNew = computed(() => !changesCollection(props.plan, decisions.value))
const overpowered = computed(() => props.plan.cards.filter((card) => card.overpowered))

function decideCard(id: string, action: ImportAction): void {
  decisions.value = { ...decisions.value, cards: { ...decisions.value.cards, [id]: action } }
}
</script>

<template>
  <div class="space-y-5">
    <div class="flex gap-4">
      <img
        v-if="plan.cover"
        :src="plan.cover"
        alt=""
        class="aspect-[2/3] w-20 shrink-0 self-start rounded-md border border-wb-line object-cover"
      />
      <div class="min-w-0 space-y-1">
        <h3 class="wb-heading break-words">{{ info.title }}</h3>
        <p class="wb-hint">
          <template v-if="info.author">by {{ info.author }} &middot; </template>version {{ info.release }}
          &middot; {{ plan.cards.length }} {{ plan.cards.length === 1 ? 'card' : 'cards' }}<template v-if="plan.core_cards.length > 0"> and {{ plan.core_cards.length }} core {{ plan.core_cards.length === 1 ? 'card' : 'cards' }}</template>
          <template v-if="info.age_rating !== null"> &middot; from {{ info.age_rating }} years</template>
        </p>
        <p v-if="info.description" class="wb-body break-words">{{ info.description }}</p>
        <p v-if="info.copyright" class="wb-hint break-words">{{ info.copyright }}</p>
        <p class="wb-hint">
          License:
          <a
            v-if="info.license && info.license_url"
            :href="info.license_url"
            target="_blank"
            rel="noopener noreferrer"
            class="underline hover:text-wb-strong"
          >{{ info.license }}</a>
          <template v-else>{{ info.license || 'not stated' }}</template>
        </p>
        <p v-if="info.content_warnings.length > 0" class="wb-hint text-wb-warn">
          Content: {{ info.content_warnings.join(', ') }}
        </p>
      </div>
    </div>

    <UiNotice v-if="nothingNew" tone="info">With these choices your collection stays as it is.</UiNotice>
    <UiNotice v-for="warning in plan.warnings" :key="warning" tone="info">{{ warning }}</UiNotice>
    <UiNotice v-if="overpowered.length > 0" tone="warn">
      Overpowered for their price: {{ overpowered.map((card) => card.definition.name).join(', ') }}.
    </UiNotice>
    <UiNotice v-if="plan.deck && !plan.deck.validation.valid" tone="warn">
      The deck cannot be played yet: {{ plan.deck.validation.errors.join(' ') }}
    </UiNotice>

    <div v-if="plan.deck" class="flex flex-wrap items-center justify-between gap-3 rounded-md border border-wb-line px-3 py-2.5">
      <div class="min-w-0">
        <div class="wb-label truncate">Deck: {{ plan.deck.name }}</div>
        <div class="wb-hint">
          {{ plan.deck.variant }}, {{ plan.deck.validation.total_cards }} cards
          <template v-if="plan.deck.current_release">&middot; yours is version {{ plan.deck.current_release }}</template>
        </div>
      </div>
      <div class="flex items-center gap-2">
        <UiBadge :tone="TONES[plan.deck.status]">{{ statusLabel(plan.deck) }}</UiBadge>
        <UiSelect
          v-if="plan.deck.options.length > 1"
          class="w-40"
          aria-label="What to do with the deck"
          :model-value="decisions.deck ?? plan.deck.default"
          :options="actionOptions(plan.deck)"
          :disabled="disabled"
          @update:model-value="decisions = { ...decisions, deck: $event as ImportAction }"
        />
      </div>
    </div>

    <ul v-if="plan.cards.length > 0" class="max-h-80 space-y-1.5 overflow-y-auto pr-1">
      <li
        v-for="card in plan.cards"
        :key="card.card_id"
        class="flex flex-wrap items-center gap-3 rounded-md border border-wb-line px-3 py-2"
      >
        <img
          v-if="card.thumbnail"
          :src="card.thumbnail"
          alt=""
          class="h-14 w-10 shrink-0 rounded-md object-cover"
        />
        <span v-else class="flex h-14 w-10 shrink-0 items-center justify-center rounded-md bg-wb-canvas">
          <ImageOff class="h-4 w-4 text-wb-muted" aria-hidden="true" />
        </span>
        <div class="min-w-0 flex-1 basis-48">
          <div class="wb-label truncate">{{ card.definition.name }}</div>
          <div class="wb-hint">
            {{ card.definition.cost }} Ember &middot; {{ card.definition.kind.toLowerCase() }} &middot;
            {{ card.definition.rarity.toLowerCase() }}
          </div>
          <div v-if="card.definition.rules_text" class="wb-hint line-clamp-2"><CardRulesText :card="card.definition" /></div>
        </div>
        <UiBadge :tone="TONES[card.status]">{{ statusLabel(card) }}</UiBadge>
        <UiSelect
          v-if="card.options.length > 1"
          class="w-40"
          :aria-label="`What to do with ${card.definition.name}`"
          :model-value="decisions.cards[card.card_id] ?? card.default"
          :options="actionOptions(card)"
          :disabled="disabled"
          @update:model-value="decideCard(card.card_id, $event as ImportAction)"
        />
      </li>
    </ul>

    <PackageCoreCards v-if="plan.core_cards.length > 0" :cards="plan.core_cards" />
  </div>
</template>
