<script setup lang="ts">
import { computed } from 'vue'
import { Plus, Trash2 } from 'lucide-vue-next'
import type { AbilityBlock, CardKind } from '@/types/cards'
import { describeKeyword } from '@/utils/cardGlossary'
import {
  EFFECT_OPTIONS,
  FLAT_EFFECTS,
  KEYWORD_KEYS,
  MAX_SACRIFICE_DICE,
  TRIGGER_OPTIONS,
  VALUED_KEYWORDS,
  parseKeywordTag,
  targetOptions,
} from '@/utils/cardRulesClient'
import { SCALABLE_EFFECTS } from '@/utils/discardScaling'
import CardAbilityBadge from '@/components/cards/CardAbilityBadge.vue'
import CardAbilityTag from '@/components/cards/CardAbilityTag.vue'
import CardAbilityScaling from '@/components/cards/CardAbilityScaling.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiCheckbox from '@/components/ui/UiCheckbox.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiSelect from '@/components/ui/UiSelect.vue'

const MAX_ABILITIES = 5

const keywords = defineModel<string[]>('keywords', { default: () => [] })
const abilities = defineModel<AbilityBlock[]>('abilities', { default: () => [] })

const props = withDefaults(defineProps<{ kind: CardKind; disabled?: boolean }>(), { disabled: false })

// Only a fighter can take sacrificed dice, be damaged or be healed.
const FIGHTER_TRIGGERS = new Set(['ON_SACRIFICE', 'ON_DAMAGED', 'ON_HEALED'])
const triggerOptions = computed(() =>
  TRIGGER_OPTIONS.filter((o) => !FIGHTER_TRIGGERS.has(String(o.value)) || props.kind === 'FIGHTER'),
)

const DICE_COST_OPTIONS = Array.from({ length: MAX_SACRIFICE_DICE }, (_, idx) => ({
  value: idx + 1,
  label: idx === 0 ? '1 die' : `${idx + 1} dice`,
}))

const GRANT_KEYWORD_OPTIONS = KEYWORD_KEYS.map((key) => ({
  value: key,
  label: key.charAt(0) + key.slice(1).toLowerCase(),
}))

const keywordMap = computed(() => {
  const map = new Map<string, number>()
  for (const raw of keywords.value) {
    const { key, value } = parseKeywordTag(raw)
    if (key) map.set(key, value)
  }
  return map
})

const activeKeywordInfos = computed(() => keywords.value.map((raw) => describeKeyword(raw)))

function isActive(key: string): boolean {
  return keywordMap.value.has(key)
}

function kwValue(key: string): number {
  return keywordMap.value.get(key) ?? 1
}

function toggleKeyword(key: string): void {
  if (props.disabled) return
  if (isActive(key)) {
    keywords.value = keywords.value.filter((raw) => parseKeywordTag(raw).key !== key)
    return
  }
  const tag = VALUED_KEYWORDS.has(key) ? `${key}:1` : key
  keywords.value = [...keywords.value, tag]
}

function setKeywordValue(key: string, raw: number | string | null): void {
  const num = Math.max(1, Math.min(5, Number(raw) || 1))
  keywords.value = keywords.value.map((entry) =>
    parseKeywordTag(entry).key === key ? `${key}:${num}` : entry,
  )
}

function addAbility(): void {
  if (props.disabled || abilities.value.length >= MAX_ABILITIES) return
  abilities.value = [
    ...abilities.value,
    {
      trigger: 'ON_PLAY',
      effect: 'DAMAGE',
      target: 'ENEMY_FIGHTER',
      amount: 1,
      keyword: null,
      die_min: null,
      die_exact: null,
      pair: false,
    },
  ]
}

function removeAbility(index: number): void {
  if (props.disabled) return
  abilities.value = abilities.value.filter((_, idx) => idx !== index)
}

function patchAbility(index: number, patch: Partial<AbilityBlock>): void {
  abilities.value = abilities.value.map((item, idx) =>
    idx === index ? { ...item, ...patch } : item,
  )
}

function onTriggerChange(index: number, raw: string | number | null): void {
  const trigger = String(raw || 'ON_PLAY')
  if (trigger !== 'ON_SACRIFICE') {
    patchAbility(index, { trigger, dice_cost: null })
    return
  }
  patchAbility(index, { trigger, dice_cost: 1, die_min: null, die_exact: null, pair: false })
}

function onEffectChange(index: number, nextEffect: string | number | null): void {
  const effect = String(nextEffect || 'DAMAGE')
  const current = abilities.value[index]
  if (!current) return
  const fits = targetOptions(effect).some((option) => option.value === current.target)
  const target = fits ? current.target : effect === 'BREAK_SEAL' ? 'ENEMY_SEAL' : 'ENEMY_FIGHTER'
  if (effect === 'GRANT_KEYWORD') {
    patchAbility(index, { effect, target, keyword: current.keyword || 'SWIFT', per_discard: null })
    return
  }
  const perDiscard = SCALABLE_EFFECTS.has(effect) ? current.per_discard : null
  patchAbility(index, { effect, target, keyword: null, per_discard: perDiscard })
}

function grantKey(ab: AbilityBlock): string {
  return ab.keyword ? parseKeywordTag(ab.keyword).key : 'SWIFT'
}

function grantVal(ab: AbilityBlock): number {
  return ab.keyword ? parseKeywordTag(ab.keyword).value : 1
}

function onGrantKeyChange(index: number, rawKey: string | number | null): void {
  const key = String(rawKey || 'SWIFT')
  const next = VALUED_KEYWORDS.has(key) ? `${key}:1` : key
  patchAbility(index, { keyword: next })
}

function onGrantValChange(index: number, rawVal: string | number | null): void {
  const ab = abilities.value[index]
  if (!ab) return
  const key = grantKey(ab)
  const num = Math.max(1, Math.min(5, Number(rawVal) || 1))
  patchAbility(index, { keyword: `${key}:${num}` })
}

function optionalNumber(raw: string | number | null): number | null {
  if (raw === '' || raw === null) return null
  const num = Number(raw)
  if (!Number.isFinite(num)) return null
  return Math.max(1, Math.min(12, Math.trunc(num)))
}
</script>

<template>
  <div class="space-y-5">
    <!-- Keywords -->
    <div class="space-y-2.5">
      <div class="wb-label">Keywords</div>
      <div class="flex flex-wrap gap-2">
        <button
          v-for="key in KEYWORD_KEYS"
          :key="key"
          type="button"
          :disabled="disabled"
          class="rounded-md border px-2.5 py-1 wb-hint font-medium transition-colors disabled:opacity-50"
          :class="
            isActive(key)
              ? 'border-wb-info/60 bg-wb-info-soft text-wb-info-text'
              : 'border-wb-line bg-wb-raised text-wb-muted hover:border-wb-line-strong hover:text-wb-strong'
          "
          @click="toggleKeyword(key)"
        >
          {{ key.charAt(0) + key.slice(1).toLowerCase() }}
        </button>
      </div>

      <div
        v-for="key in KEYWORD_KEYS.filter((k) => VALUED_KEYWORDS.has(k) && isActive(k))"
        :key="`val-${key}`"
        class="flex items-center gap-3 max-w-xs"
      >
        <span class="wb-hint text-wb-muted w-24">
          {{ key.charAt(0) + key.slice(1).toLowerCase() }} value
        </span>
        <UiInput
          :model-value="kwValue(key)"
          type="number"
          min="1"
          max="5"
          size="sm"
          :disabled="disabled"
          @update:model-value="(val) => setKeywordValue(key, val)"
        />
      </div>

      <div v-if="activeKeywordInfos.length > 0" class="flex flex-wrap gap-1.5 pt-1">
        <CardAbilityBadge
          v-for="kw in activeKeywordInfos"
          :key="`preview-${kw.key}`"
          :label="kw.label"
          :title="kw.label"
          :description="kw.description"
          tone="info"
        />
      </div>
    </div>

    <!-- Ability blocks -->
    <div class="space-y-3">
      <div class="flex items-center justify-between gap-2">
        <div class="wb-label">Abilities ({{ abilities.length }} / {{ MAX_ABILITIES }})</div>
        <UiButton
          size="sm"
          variant="secondary"
          :icon="Plus"
          :disabled="disabled || abilities.length >= MAX_ABILITIES"
          @click="addAbility"
        >
          Add ability
        </UiButton>
      </div>

      <p v-if="abilities.length === 0" class="wb-hint text-wb-muted">
        No custom abilities yet. Add up to {{ MAX_ABILITIES }} trigger/effect blocks.
      </p>

      <div
        v-for="(ab, idx) in abilities"
        :key="idx"
        class="rounded-xl border border-wb-line bg-wb-canvas p-3 space-y-3"
      >
        <div class="flex items-center justify-between gap-2">
          <CardAbilityTag :ability="ab" />
          <UiIconButton
            :icon="Trash2"
            label="Remove ability"
            size="sm"
            :disabled="disabled"
            @click="removeAbility(idx)"
          />
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <UiField label="Trigger">
            <UiSelect
              :model-value="ab.trigger"
              :options="triggerOptions"
              size="sm"
              :disabled="disabled"
              @update:model-value="(val) => onTriggerChange(idx, val)"
            />
          </UiField>
          <UiField label="Effect">
            <UiSelect
              :model-value="ab.effect"
              :options="EFFECT_OPTIONS"
              size="sm"
              :disabled="disabled"
              @update:model-value="(val) => onEffectChange(idx, val)"
            />
          </UiField>
          <UiField label="Target">
            <UiSelect
              :model-value="ab.target"
              :options="targetOptions(ab.effect)"
              size="sm"
              :disabled="disabled"
              @update:model-value="(val) => patchAbility(idx, { target: String(val || 'SELF') })"
            />
          </UiField>
          <UiField v-if="!FLAT_EFFECTS.has(ab.effect)" label="Amount">
            <UiInput
              :model-value="ab.amount"
              type="number"
              min="-10"
              max="20"
              size="sm"
              :disabled="disabled"
              @update:model-value="(val) => patchAbility(idx, { amount: Number(val ?? 0) })"
            />
          </UiField>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-4 gap-3 items-end">
          <UiField v-if="ab.effect === 'GRANT_KEYWORD'" label="Granted keyword">
            <UiSelect
              :model-value="grantKey(ab)"
              :options="GRANT_KEYWORD_OPTIONS"
              size="sm"
              :disabled="disabled"
              @update:model-value="(val) => onGrantKeyChange(idx, val)"
            />
          </UiField>
          <UiField
            v-if="ab.effect === 'GRANT_KEYWORD' && VALUED_KEYWORDS.has(grantKey(ab))"
            label="Keyword value"
          >
            <UiInput
              :model-value="grantVal(ab)"
              type="number"
              min="1"
              max="5"
              size="sm"
              :disabled="disabled"
              @update:model-value="(val) => onGrantValChange(idx, val)"
            />
          </UiField>
          <CardAbilityScaling
            v-if="SCALABLE_EFFECTS.has(ab.effect)"
            :model-value="ab.per_discard ?? null"
            :disabled="disabled"
            @update:model-value="(val) => patchAbility(idx, { per_discard: val })"
          />
          <UiField v-if="ab.trigger === 'ON_SACRIFICE'" label="Dice to sacrifice">
            <UiSelect
              :model-value="ab.dice_cost ?? 1"
              :options="DICE_COST_OPTIONS"
              size="sm"
              :disabled="disabled"
              @update:model-value="(val) => patchAbility(idx, { dice_cost: Number(val ?? 1) })"
            />
          </UiField>
          <UiField v-if="ab.trigger !== 'ON_SACRIFICE'" label="Die min (1-12)">
            <UiInput
              :model-value="ab.die_min ?? null"
              type="number"
              min="1"
              max="12"
              placeholder="Optional"
              size="sm"
              :disabled="disabled"
              @update:model-value="(val) => patchAbility(idx, { die_min: optionalNumber(val) })"
            />
          </UiField>
          <UiField v-if="ab.trigger !== 'ON_SACRIFICE'" label="Die exact (1-12)">
            <UiInput
              :model-value="ab.die_exact ?? null"
              type="number"
              min="1"
              max="12"
              placeholder="Optional"
              size="sm"
              :disabled="disabled"
              @update:model-value="(val) => patchAbility(idx, { die_exact: optionalNumber(val) })"
            />
          </UiField>
          <div v-if="ab.trigger !== 'ON_SACRIFICE'" class="pb-1.5">
            <UiCheckbox
              :model-value="Boolean(ab.pair)"
              label="Requires pair"
              :disabled="disabled"
              @update:model-value="(val) => patchAbility(idx, { pair: Boolean(val) })"
            />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
