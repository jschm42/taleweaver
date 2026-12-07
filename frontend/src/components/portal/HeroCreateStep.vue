<script setup lang="ts">
/**
 * A new own character on the hero selection: the player names and describes a hero, may let the
 * AI suggest or improve the description, and generates the profile and stats, shaped by what a
 * player knows of the adventure (title, tone, teaser). The result is shown as a hero card; the
 * dialog saves it to "My characters", draws its portrait in the adventure's style when the
 * player asks for one (standard or high quality image model) and starts with it. Nothing is
 * stored before that.
 * Styles: skins/heroSelect.css.
 */
import { computed, ref, watch } from 'vue'
import { Lightbulb, Sparkles } from 'lucide-vue-next'
import { api } from '@/composables/useApi'
import { notificationService } from '@/services/notificationService'
import type { GeneratedCharacter, HeroCard, HeroPreset, PortraitQuality } from '@/types/heroes'
import HeroPickCard from './HeroPickCard.vue'

const MAX_PROMPT = 2000

const props = defineProps<{
  templateId: string
  knownTags: Set<string>
  /** Locks the form while the dialog saves and starts. */
  locked?: boolean
  /** Image generation is ready: the player may have a portrait drawn. */
  canDrawPortrait?: boolean
}>()

const emit = defineEmits<{
  /** The generated sheet ready to save, or null while there is none. */
  change: [sheet: Partial<HeroPreset> | null]
  busy: [busy: boolean]
}>()

const name = ref('')
const prompt = ref('')
const useSetting = ref(true)
const drawPortrait = ref(true)
const quality = ref<PortraitQuality>('standard')
const QUALITIES: { value: PortraitQuality; label: string }[] = [
  { value: 'standard', label: 'Standard' },
  { value: 'high', label: 'High quality' },
]
/** The portrait to draw when the hero is saved, or null for none. */
const portrait = computed<PortraitQuality | null>(() => (props.canDrawPortrait && drawPortrait.value ? quality.value : null))
const suggesting = ref(false)
const generating = ref(false)
const sheet = ref<GeneratedCharacter | null>(null)
const busy = computed(() => suggesting.value || generating.value)
const disabled = computed(() => busy.value || Boolean(props.locked))
const ideaLabel = computed(() => (prompt.value.trim() ? 'Improve description' : 'Suggest an idea'))
watch(busy, (value) => emit('busy', value))

function errorText(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback
}

async function suggest(): Promise<void> {
  suggesting.value = true
  try {
    prompt.value = await api.suggestNewHeroIdea(props.templateId, {
      prompt: prompt.value,
      name: name.value,
      use_setting: useSetting.value,
    })
  } catch (error: unknown) {
    notificationService.error(errorText(error, 'Failed to write a character idea.'))
  } finally {
    suggesting.value = false
  }
}

async function generate(): Promise<void> {
  generating.value = true
  try {
    const result = await api.generateNewHero(props.templateId, {
      prompt: prompt.value,
      name: name.value,
      use_setting: useSetting.value,
      parts: ['profile', 'stats'],
    })
    sheet.value = result
    if (result.name) name.value = result.name
    emit('change', { ...result, name: name.value.trim() || result.name })
  } catch (error: unknown) {
    notificationService.error(errorText(error, 'Failed to generate the character.'))
  } finally {
    generating.value = false
  }
}

/** A renamed hero keeps the generated sheet under the new name. */
watch(name, (value) => {
  if (sheet.value && value.trim()) emit('change', { ...sheet.value, name: value.trim() })
})

const card = computed<HeroCard | null>(() => {
  const value = sheet.value
  if (!value) return null
  return {
    id: 'new',
    source: 'library',
    name: name.value.trim() || value.name || 'New hero',
    role: value.role ?? '',
    teaser: value.teaser ?? '',
    description: value.description ?? '',
    profile_image: null,
    tags: value.tags ?? [],
    attributes: {
      strength: value.strength ?? 10,
      dexterity: value.dexterity ?? 10,
      intelligence: value.intelligence ?? 10,
      wisdom: value.wisdom ?? 10,
      charisma: value.charisma ?? 10,
      armor_class: value.armor_class ?? 10,
    },
    vitals: { hp: value.hp ?? 100, stamina: value.stamina ?? 100, mana: value.mana ?? 0 },
  }
})

defineExpose({ card, portrait })
</script>

<template>
  <div class="tw-hero-create">
    <form class="tw-hero-create-form" @submit.prevent="generate">
      <label class="tw-hero-create-label" for="hero-create-name">Name</label>
      <input
        id="hero-create-name"
        v-model="name"
        type="text"
        maxlength="100"
        placeholder="Leave empty to let the AI choose"
        class="tw-hero-create-field"
        :disabled="disabled"
      />
      <label class="tw-hero-create-label" for="hero-create-prompt">Who is your hero?</label>
      <textarea
        id="hero-create-prompt"
        v-model="prompt"
        rows="6"
        :maxlength="MAX_PROMPT"
        placeholder="e.g. A retired lighthouse keeper who still counts the ships at night."
        class="tw-hero-create-field resize-none"
        :disabled="disabled"
      ></textarea>
      <label class="flex items-center gap-2 text-sm">
        <input v-model="useSetting" type="checkbox" class="tw-hero-pick-checkbox" :disabled="disabled" />
        <span>Fit the hero to this adventure</span>
      </label>
      <fieldset v-if="props.canDrawPortrait" class="tw-hero-create-portrait">
        <legend class="sr-only">Portrait</legend>
        <label class="flex items-center gap-2 text-sm">
          <input v-model="drawPortrait" type="checkbox" class="tw-hero-pick-checkbox" :disabled="props.locked" />
          <span>Draw a portrait in this adventure's style</span>
        </label>
        <div v-if="drawPortrait" class="tw-hero-create-quality" role="radiogroup" aria-label="Portrait quality">
          <label v-for="option in QUALITIES" :key="option.value" class="flex items-center gap-2 text-sm">
            <input v-model="quality" type="radio" name="hero-portrait-quality" :value="option.value" :disabled="props.locked" />
            <span>{{ option.label }}</span>
          </label>
        </div>
      </fieldset>
      <div class="flex flex-wrap gap-3">
        <button type="button" class="tw-dialog-button tw-dialog-button--ghost" :disabled="disabled" @click="suggest">
          <span v-if="suggesting" class="w-4 h-4 border-2 border-current/30 border-t-current rounded-full animate-spin"></span>
          <Lightbulb v-else class="w-4 h-4" />
          <span>{{ ideaLabel }}</span>
        </button>
        <button type="submit" class="tw-dialog-button" :disabled="disabled || !prompt.trim()">
          <span v-if="generating" class="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin"></span>
          <Sparkles v-else class="w-4 h-4" />
          <span>{{ generating ? 'Writing...' : sheet ? 'Generate again' : 'Generate hero' }}</span>
        </button>
      </div>
      <p class="tw-muted text-xs">
        The hero is saved to "My characters" when you start{{ portrait ? ', after the portrait is drawn' : '' }}.
      </p>
    </form>

    <div class="tw-hero-create-preview" aria-live="polite">
      <HeroPickCard v-if="card" :hero="card" size="md" :selected="true" :known-tags="props.knownTags" />
      <div v-else class="tw-hero-create-empty tw-muted text-sm">
        {{ generating ? 'Your hero is being written...' : 'Your hero appears here.' }}
      </div>
    </div>
  </div>
</template>
