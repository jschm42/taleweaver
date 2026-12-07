<script setup lang="ts">
/** One character sheet: profile, portrait, tags, vitals and attributes, optionally AI generated. */
import { computed, ref } from 'vue'
import { ImagePlus, Trash2, Upload, UserRound } from 'lucide-vue-next'
import type { CharacterGenerator as Generator, GeneratedCharacter, HeroPreset } from '@/types/heroes'
import { getImageUrl } from '@/utils/game_icons'
import EditorImageLightbox from '@/components/editor/EditorImageLightbox.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiInput from '@/components/ui/UiInput.vue'
import UiMultiCombobox from '@/components/ui/UiMultiCombobox.vue'
import UiSection from '@/components/ui/UiSection.vue'
import UiTextarea from '@/components/ui/UiTextarea.vue'
import CharacterGenerator from '@/components/characters/CharacterGenerator.vue'
import { cleanTags } from './heroCast'

const preset = defineModel<HeroPreset>({ required: true })

const props = withDefaults(
  defineProps<{
    knownTags: string[]
    /** Portrait actions need the preset saved on the server first. */
    isSaved: boolean
    /** Hint under the vitals; the library has its own. */
    note?: string
    deleteLabel?: string
    /** AI generation of the sheet; omitted = no generator on this form. */
    generator?: Generator
    /** Vitals and attributes on this form (an adventure character has a Stats tab instead). */
    showStats?: boolean
  }>(),
  {
    note: '',
    deleteLabel: 'Delete hero',
    generator: undefined,
    showStats: true,
  },
)

const emit = defineEmits<{
  'draw-portrait': []
  'upload-portrait': []
  delete: []
}>()

const NUMBER_FIELDS = [
  { key: 'hp', label: 'HP' },
  { key: 'stamina', label: 'Stamina' },
  { key: 'mana', label: 'Mana' },
  { key: 'strength', label: 'Strength' },
  { key: 'dexterity', label: 'Dexterity' },
  { key: 'intelligence', label: 'Intelligence' },
  { key: 'wisdom', label: 'Wisdom' },
  { key: 'charisma', label: 'Charisma' },
  { key: 'armor_class', label: 'Armor class' },
] as const

const tags = computed({
  get: () => preset.value.tags,
  set: (value: string[]) => {
    preset.value.tags = cleanTags(value)
  },
})

const portrait = computed(() => getImageUrl(preset.value.profile_image) || preset.value.profile_image || '')

/** The AI is writing the sheet: the fields are locked until it is done. */
const generating = ref(false)
const enlarged = ref<string | null>(null)

const hasProfile = computed(() => Boolean(preset.value.role.trim() || preset.value.description.trim()))

/** The generated fields replace the form's; id, portrait and voice stay. */
function applyGenerated(sheet: GeneratedCharacter): void {
  Object.assign(preset.value, sheet, {
    name: sheet.name || preset.value.name,
    tags: sheet.tags ? cleanTags(sheet.tags) : preset.value.tags,
  })
}

function setNumber(key: (typeof NUMBER_FIELDS)[number]['key'], raw: string): void {
  const value = Number.parseInt(raw, 10)
  preset.value[key] = Number.isFinite(value) ? value : 0
}
</script>

<template>
  <div class="space-y-6">
    <CharacterGenerator
      v-if="props.generator"
      :key="preset.id"
      :generator="props.generator"
      :name="preset.name"
      :has-profile="hasProfile"
      :sheet="preset as unknown as Record<string, unknown>"
      @generated="applyGenerated"
      @busy="generating = $event"
    />
    <fieldset :disabled="generating" :aria-busy="generating" class="m-0 min-w-0 space-y-6 border-0 p-0">
      <div class="flex flex-col gap-4 sm:flex-row">
        <div class="flex shrink-0 flex-col items-center gap-2">
          <span class="flex h-40 w-28 items-center justify-center overflow-hidden rounded-xl bg-wb-sunken">
            <button
              v-if="portrait"
              type="button"
              class="h-full w-full cursor-zoom-in focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wb-accent"
              aria-label="View the portrait in full size"
              @click="enlarged = portrait"
            >
              <img :src="portrait" :alt="preset.name" class="h-full w-full object-cover" />
            </button>
            <UserRound v-else class="h-8 w-8 text-wb-muted" />
          </span>
          <UiButton size="sm" variant="ai" :icon="ImagePlus" :disabled="!props.isSaved" @click="emit('draw-portrait')">Draw</UiButton>
          <UiButton size="sm" :icon="Upload" :disabled="!props.isSaved" @click="emit('upload-portrait')">Upload</UiButton>
          <p v-if="!props.isSaved" class="wb-hint max-w-28 text-center">Save your changes first.</p>
        </div>
        <div class="grid flex-1 gap-4 md:grid-cols-2">
          <UiField label="Name" required>
            <UiInput v-model="preset.name" />
          </UiField>
          <UiField label="Role" hint="Class or narrative role, e.g. Rogue.">
            <UiInput v-model="preset.role" />
          </UiField>
          <UiField label="Teaser" hint="One line on the selection card." class="md:col-span-2" :count="preset.teaser.length" :max-length="160">
            <UiInput v-model="preset.teaser" />
          </UiField>
          <UiField label="Tags" hint="Scripts check these, e.g. mage, elf." class="md:col-span-2">
            <UiMultiCombobox v-model="tags" :options="props.knownTags" placeholder="Add tags..." />
          </UiField>
        </div>
      </div>

      <UiSection title="Profile">
        <div class="grid gap-4 md:grid-cols-2">
          <UiField label="Description" class="md:col-span-2">
            <UiTextarea v-model="preset.description" :rows="3" auto-grow />
          </UiField>
          <UiField label="Goal">
            <UiTextarea v-model="preset.goal" :rows="2" auto-grow />
          </UiField>
          <UiField label="Personality">
            <UiTextarea v-model="preset.character" :rows="2" auto-grow />
          </UiField>
          <UiField label="Appearance" hint="English image keywords for the portrait." class="md:col-span-2">
            <UiInput v-model="preset.appearance" />
          </UiField>
        </div>
      </UiSection>

      <UiSection v-if="props.showStats" title="Vitals and attributes">
        <div class="grid grid-cols-3 gap-3 xl:grid-cols-9">
          <UiField v-for="field in NUMBER_FIELDS" :key="field.key" :label="field.label">
            <UiInput type="number" size="sm" :model-value="String(preset[field.key])" @update:model-value="setNumber(field.key, String($event))" />
          </UiField>
        </div>
        <p v-if="props.note" class="wb-hint mt-2">{{ props.note }}</p>
      </UiSection>

      <div class="flex items-center justify-between">
        <span class="wb-mono text-wb-muted">{{ preset.id }}</span>
        <UiButton size="sm" variant="danger" :icon="Trash2" @click="emit('delete')">{{ props.deleteLabel }}</UiButton>
      </div>
    </fieldset>
    <EditorImageLightbox :image-url="enlarged" @close="enlarged = null" />
  </div>
</template>
