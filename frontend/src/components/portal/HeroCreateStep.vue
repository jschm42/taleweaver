<script setup lang="ts">
/**
 * A new own character on the hero selection: the player names and describes a hero, may let the
 * AI suggest or improve the description, and generates the profile and stats, shaped by what a
 * player knows of the adventure (title, tone, teaser). The result is shown in the hero detail view. Below
 * it the player may draw a portrait in the adventure's style (standard or high quality image
 * model), look at it and draw again or remove it. The portrait is a draft until the dialog saves
 * the hero to "My characters" and starts with it; a draft nobody kept is deleted when the step
 * closes.
 * Styles: skins/heroSelect.css.
 */
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { ImagePlus, Lightbulb, RefreshCw, Sparkles, Trash2 } from 'lucide-vue-next'
import { api } from '@/composables/useApi'
import { notificationService } from '@/services/notificationService'
import type { GeneratedCharacter, HeroCard, HeroPreset, PortraitQuality } from '@/types/heroes'
import HeroDetailView from './HeroDetailView.vue'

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

const previewRef = ref<HTMLElement | null>(null)
const name = ref('')
const prompt = ref('')
const useSetting = ref(true)
const quality = ref<PortraitQuality>('standard')
const QUALITIES: { value: PortraitQuality; label: string }[] = [
  { value: 'standard', label: 'Standard' },
  { value: 'high', label: 'High quality' },
]
/** The drawn draft portrait (a /data/ URL), or null. */
const portrait = ref<string | null>(null)
const drawing = ref(false)
const suggesting = ref(false)
const generating = ref(false)
const sheet = ref<GeneratedCharacter | null>(null)
const busy = computed(() => suggesting.value || generating.value || drawing.value)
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
    await nextTick()
    // Where the preview sits below the form (phones), the new hero would appear out of sight.
    previewRef.value?.scrollIntoView({ block: previewRef.value.offsetTop > window.innerHeight / 2 ? 'start' : 'nearest' })
  } catch (error: unknown) {
    notificationService.error(errorText(error, 'Failed to generate the character.'))
  } finally {
    generating.value = false
  }
}

/** Draws a portrait draft from the current sheet; the previous draft is replaced. */
async function draw(): Promise<void> {
  const value = sheet.value
  if (!value) return
  drawing.value = true
  try {
    portrait.value = await api.drawHeroPortraitDraft(props.templateId, {
      sheet: {
        name: name.value.trim() || value.name || '',
        role: value.role ?? '',
        appearance: value.appearance ?? '',
        description: value.description ?? '',
      },
      quality: quality.value,
      replace: portrait.value,
    })
  } catch (error: unknown) {
    notificationService.error(errorText(error, 'Failed to draw the portrait.'))
  } finally {
    drawing.value = false
  }
}

function discard(url: string | null): void {
  if (!url) return
  api.discardHeroPortraitDraft(props.templateId, url).catch((error: unknown) => {
    console.warn('The portrait draft could not be deleted.', error)
  })
}

function removePortrait(): void {
  discard(portrait.value)
  portrait.value = null
}

/** A kept draft was already moved to the library; deleting it then does nothing. */
onBeforeUnmount(() => discard(portrait.value))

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
    profile_image: portrait.value,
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
      <p class="tw-muted text-xs">The hero is saved to "My characters" when you start.</p>
    </form>

    <div ref="previewRef" class="tw-hero-create-preview" aria-live="polite">
      <HeroDetailView v-if="card" :hero="card" :known-tags="props.knownTags" />
      <div v-if="card && props.canDrawPortrait" class="tw-hero-create-portrait">
        <div class="tw-hero-create-quality" role="radiogroup" aria-label="Portrait quality">
          <label v-for="option in QUALITIES" :key="option.value" class="flex items-center gap-2 text-sm">
            <input v-model="quality" type="radio" name="hero-portrait-quality" :value="option.value" :disabled="disabled" />
            <span>{{ option.label }}</span>
          </label>
        </div>
        <div class="flex flex-wrap gap-3">
          <button type="button" class="tw-dialog-button tw-dialog-button--ghost" :disabled="disabled" @click="draw">
            <span v-if="drawing" class="w-4 h-4 border-2 border-current/30 border-t-current rounded-full animate-spin"></span>
            <component :is="portrait ? RefreshCw : ImagePlus" v-else class="w-4 h-4" />
            <span>{{ drawing ? 'Drawing...' : portrait ? 'Draw again' : 'Draw a portrait' }}</span>
          </button>
          <button v-if="portrait" type="button" class="tw-dialog-button tw-dialog-button--ghost" :disabled="disabled" @click="removePortrait">
            <Trash2 class="w-4 h-4" />
            <span>Remove portrait</span>
          </button>
        </div>
      </div>
      <div v-if="!card" class="tw-hero-create-empty tw-muted text-sm">
        {{ generating ? 'Your hero is being written...' : 'Your hero appears here.' }}
      </div>
    </div>
  </div>
</template>
