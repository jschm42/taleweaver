<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Lightbulb, Sparkles } from 'lucide-vue-next'
import type { CardDefinition, CardKind, CardRarity } from '@/types/cards'
import { cardsService } from '@/services/cardsService'
import { useToast } from '@/composables/useToast'
import { CARD_KIND_OPTIONS, CARD_RARITY_OPTIONS } from '@/utils/cardRulesClient'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'

const MAX_PROMPT = 1500

const props = defineProps<{
  name: string
}>()

const emit = defineEmits<{
  generated: [draft: CardDefinition]
  busy: [busy: boolean]
}>()

const toast = useToast()
const prompt = ref('')
const kind = ref<string>('')
const rarity = ref<string>('')
const minCost = ref<number>(0)
const maxCost = ref<number>(7)
const suggesting = ref(false)
const generating = ref(false)

const busy = computed(() => suggesting.value || generating.value)
const ideaLabel = computed(() => (prompt.value.trim() ? 'Improve description' : 'Suggest idea'))

watch(busy, (val) => emit('busy', val))

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback
}

async function suggest(): Promise<void> {
  suggesting.value = true
  try {
    const res = await cardsService.suggestCardIdea({
      prompt: prompt.value,
      name: props.name,
      kind: (kind.value || null) as CardKind | null,
      rarity: (rarity.value || null) as CardRarity | null,
    })
    prompt.value = res.text
  } catch (err: unknown) {
    toast.error(errorText(err, 'Failed to write a card idea.'))
  } finally {
    suggesting.value = false
  }
}

async function generate(): Promise<void> {
  const low = Math.max(0, Math.min(7, Number(minCost.value ?? 0)))
  const high = Math.max(low, Math.min(7, Number(maxCost.value ?? 7)))
  minCost.value = low
  maxCost.value = high

  generating.value = true
  try {
    const res = await cardsService.generateCardDraft({
      prompt: prompt.value,
      name: props.name,
      kind: (kind.value || null) as CardKind | null,
      rarity: (rarity.value || null) as CardRarity | null,
      min_cost: low,
      max_cost: high,
    })
    emit('generated', res.definition)
    toast.success('Card draft generated. Review the values and save.')
  } catch (err: unknown) {
    toast.error(errorText(err, 'Failed to generate card draft.'))
  } finally {
    generating.value = false
  }
}
</script>

<template>
  <section class="space-y-3 rounded-xl border border-wb-line bg-wb-sunken p-4" aria-label="Generate card with AI">
    <div>
      <p class="wb-hint text-wb-muted">
        Describe a card concept and constraints. The model drafts stats, abilities, flavor text, and an illustration prompt without overwriting your author, copyright, or version fields.
      </p>
    </div>

    <UiField
      label="Card concept"
      hint="Theme, role, dice hook, or visual mood. Leave empty for a surprise."
      :count="prompt.length"
      :max-length="MAX_PROMPT"
    >
      <UiTextarea
        v-model="prompt"
        :disabled="busy"
        :rows="2"
        auto-grow
        :maxlength="MAX_PROMPT"
        placeholder="e.g. A clockwork raven that deals spark damage when played and boosts a die on a pair"
      />
    </UiField>

    <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
      <UiField label="Kind">
        <UiSelect v-model="kind" :options="CARD_KIND_OPTIONS" placeholder="Any" :disabled="busy" size="sm" />
      </UiField>
      <UiField label="Rarity">
        <UiSelect v-model="rarity" :options="CARD_RARITY_OPTIONS" placeholder="Any" :disabled="busy" size="sm" />
      </UiField>
      <UiField label="Min cost">
        <UiInput v-model.number="minCost" type="number" min="0" max="7" :disabled="busy" size="sm" />
      </UiField>
      <UiField label="Max cost">
        <UiInput v-model.number="maxCost" type="number" min="0" max="7" :disabled="busy" size="sm" />
      </UiField>
    </div>

    <div class="flex flex-wrap gap-2">
      <UiButton size="sm" variant="ai" :icon="Lightbulb" :loading="suggesting" :disabled="busy" @click="suggest">
        {{ ideaLabel }}
      </UiButton>
      <UiButton size="sm" variant="ai" :icon="Sparkles" :loading="generating" :disabled="busy" @click="generate">
        Generate card
      </UiButton>
    </div>
  </section>
</template>
