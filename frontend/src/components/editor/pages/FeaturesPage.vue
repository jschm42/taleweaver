<script setup lang="ts">
/**
 * Feature modules: each optional module of the adventure can be on, off or follow its content
 * (auto). Saved through the editor's save bar as `features`. The token estimate below measures
 * both passes on the user's latest session, with the draft switches applied.
 */
import { computed, onMounted, ref } from 'vue'
import { useEditor } from '@/composables/editor/editorContext'
import { estimateFeatureTokens, featureService, type FeatureModuleStatus, type TokenEstimate } from '@/services/featureService'
import { appliesNow, sameSwitches, SWITCH_STATES, switchState, withSwitch, type SwitchState } from '@/components/editor/features/featureSwitches'
import PageHeader from '@/components/workbench/PageHeader.vue'
import UiCard from '@/components/ui/UiCard.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import UiNotice from '@/components/ui/UiNotice.vue'

const editor = useEditor()
const modules = ref<FeatureModuleStatus[]>([])
const loading = ref(true)
const loadError = ref<string | null>(null)

onMounted(async () => {
  try {
    modules.value = await featureService.getFeatureOverview(editor.adventureId)
  } catch (err) {
    loadError.value = err instanceof Error ? err.message : 'Failed to load the feature modules'
  } finally {
    loading.value = false
  }
})

function stateOf(id: string): SwitchState {
  return switchState(editor.form.features, id)
}

function setState(id: string, state: SwitchState): void {
  editor.form.features = withSwitch(editor.form.features, id, state)
}

const estimate = ref<TokenEstimate | null>(null)
const estimating = ref(false)
const estimateError = ref<string | null>(null)
const TOP_BLOCKS = 8
/** The switches the shown estimate was measured with. */
const estimatedFeatures = ref<unknown>(null)
const outdated = computed(() => !sameSwitches(editor.form.features, estimatedFeatures.value))

async function runEstimate(): Promise<void> {
  estimating.value = true
  estimateError.value = null
  const features = editor.form.features
  try {
    estimate.value = await estimateFeatureTokens(editor.adventureId, features)
    estimatedFeatures.value = features
  } catch (err) {
    estimateError.value = err instanceof Error ? err.message : 'Failed to estimate the token budget'
  } finally {
    estimating.value = false
  }
}

const largestBlocks = computed(() => {
  if (!estimate.value?.available) return []
  return [...estimate.value.blocks].sort((a, b) => b.tokens - a.tokens).slice(0, TOP_BLOCKS)
})

/** What the listed blocks leave of the total, so that the list adds up. */
const otherBlocks = computed(() => {
  if (!estimate.value?.available) return { count: 0, tokens: 0 }
  const listed = largestBlocks.value.reduce((sum, block) => sum + block.tokens, 0)
  return {
    count: estimate.value.blocks.length - largestBlocks.value.length,
    tokens: estimate.value.pass_totals.total - listed,
  }
})

function contentLabel(hasContent: boolean): string {
  return hasContent ? 'This adventure has content for it' : 'No content in this adventure'
}
</script>

<template>
  <div class="space-y-6">
    <PageHeader
      title="Features & token budget"
      description="Switch optional modules on or off. Auto follows the adventure's content."
    />
    <p v-if="loading" class="wb-hint">Loading the feature modules…</p>
    <p v-else-if="loadError" class="wb-body text-wb-danger">{{ loadError }}</p>
    <UiCard v-else title="Modules">
      <ul class="divide-y divide-wb-line">
        <li v-for="module in modules" :key="module.id" class="py-4 first:pt-0 last:pb-0">
          <div class="flex flex-wrap items-start justify-between gap-4">
            <div class="min-w-0 flex-1">
              <p class="wb-subheading">{{ module.label }}</p>
              <p class="wb-hint mt-0.5">{{ module.description }}</p>
              <p class="wb-hint mt-1">
                {{ contentLabel(module.has_content) }}
                · <span :class="appliesNow(stateOf(module.id), module.has_content) ? 'text-wb-accent' : 'text-wb-muted'">
                  {{ appliesNow(stateOf(module.id), module.has_content) ? 'Applies' : 'Does not apply' }}
                </span>
              </p>
            </div>
            <UiSegmented
              :model-value="stateOf(module.id)"
              :options="SWITCH_STATES"
              :label="`${module.label} switch`"
              @update:model-value="(value: SwitchState) => setState(module.id, value)"
            />
          </div>
        </li>
      </ul>
    </UiCard>
    <UiCard title="Token estimate" description="Both passes of one turn with the switches as set above. Saved switches reach sessions started after saving.">
      <div class="space-y-4">
        <div class="flex flex-wrap items-center gap-3">
          <UiButton variant="secondary" :loading="estimating" @click="runEstimate">Estimate tokens</UiButton>
          <UiSpinner v-if="estimating" label="Estimating" />
        </div>
        <p v-if="estimateError" class="wb-body text-wb-danger">{{ estimateError }}</p>
        <template v-else-if="estimate">
          <p v-if="!estimate.available" class="wb-hint">
            Start the adventure once to measure it. The estimate uses your latest session of this adventure.
          </p>
          <template v-else>
            <UiNotice v-if="outdated" tone="warn">
              The switches changed since this estimate. Estimate again to update the numbers.
            </UiNotice>
            <dl class="grid grid-cols-3 gap-4">
              <div>
                <dt class="wb-label text-wb-muted">Pass 1 (mechanics)</dt>
                <dd class="wb-subheading tabular-nums">{{ estimate.pass_totals.pass1 }} tokens</dd>
              </div>
              <div>
                <dt class="wb-label text-wb-muted">Pass 2 (narration)</dt>
                <dd class="wb-subheading tabular-nums">{{ estimate.pass_totals.pass2 }} tokens</dd>
              </div>
              <div>
                <dt class="wb-label text-wb-muted">Total</dt>
                <dd class="wb-subheading tabular-nums">{{ estimate.pass_totals.total }} tokens</dd>
              </div>
            </dl>
            <h3 class="wb-subheading">Largest prompt blocks</h3>
            <ul class="divide-y divide-wb-line">
              <li v-for="block in largestBlocks" :key="block.key" class="flex justify-between gap-4 py-2">
                <span class="wb-body">{{ block.label }} <span class="wb-hint">· {{ block.pass === 'pass1' ? 'Pass 1' : 'Pass 2' }}</span></span>
                <span class="wb-body tabular-nums">{{ block.tokens }}</span>
              </li>
              <li v-if="otherBlocks.count > 0" class="flex justify-between gap-4 py-2">
                <span class="wb-body text-wb-muted">{{ otherBlocks.count }} smaller blocks</span>
                <span class="wb-body tabular-nums">{{ otherBlocks.tokens }}</span>
              </li>
            </ul>
            <p class="wb-hint">Rough estimate: one token per four characters. Measured on your latest session of this adventure.</p>
          </template>
        </template>
      </div>
    </UiCard>
  </div>
</template>
