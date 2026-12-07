<script setup lang="ts">
/**
 * Hero selection when a session starts (docs/specs/selectable_protagonists.md). Wears the
 * adventure's dialog skin (no session skin exists yet) and sizes the hero posters by how many
 * heroes are offered. When the adventure offers both prepared heroes and the player's own
 * characters, the player first picks the kind (HeroSourceStep); own characters come with a
 * "New character" tile that opens HeroCreateStep. A tile's Details button opens the full view of
 * that hero (HeroDetailView: backstory, items, abilities); the player may also pick a tile
 * straight away. Arrow keys move the selection, Enter starts, Esc goes back or closes.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ArrowLeft, ArrowRight, Plus, X } from 'lucide-vue-next'
import type { HeroCard, HeroChoices, HeroPreset } from '@/types/heroes'
import { resolveAccent, resolveSkin, type AdventureUiTheme } from '@/skins/skinRegistry'
import HeroCreateStep from './HeroCreateStep.vue'
import HeroDetailView from './HeroDetailView.vue'
import HeroPickCard, { type HeroPickSize } from './HeroPickCard.vue'
import HeroSourceStep, { type HeroSourceKind } from './HeroSourceStep.vue'
import { HERO_STATS, originalValue, statValue } from './heroStats'

type Step = 'sources' | HeroSourceKind | 'create'

const props = defineProps<{
  isOpen: boolean
  adventureTitle: string
  choices: HeroChoices | null
  isStarting?: boolean
  /** Needed for the AI help when the player creates a new character. */
  templateId?: string | null
  /** What the start is doing right now (saving the new hero, drawing its portrait, ...). */
  progressLabel?: string
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'confirm', heroId: string, redrawPortrait: boolean): void
  /** A new own character: save it to the library with its drawn portrait, then start with it. */
  (e: 'create', sheet: Partial<HeroPreset>, portrait: string | null): void
}>()

/** Few heroes get big posters; the grid fills two rows before the cards shrink further. */
const LAYOUTS: { max: number; size: HeroPickSize; cols: string; fill: boolean }[] = [
  { max: 2, size: 'xl', cols: 'md:grid-cols-2', fill: true },
  { max: 3, size: 'lg', cols: 'sm:grid-cols-3', fill: true },
  { max: 4, size: 'md', cols: 'sm:grid-cols-2 lg:grid-cols-4', fill: false },
  { max: 6, size: 'sm', cols: 'sm:grid-cols-2 lg:grid-cols-3', fill: false },
  { max: Infinity, size: 'xs', cols: 'sm:grid-cols-3 lg:grid-cols-4', fill: false },
]

const TITLES: Record<Step, string> = {
  sources: 'Choose your hero',
  adventure: 'Choose your hero',
  library: 'Your characters',
  create: 'Create your hero',
}

const dialogRef = ref<HTMLElement | null>(null)
const createRef = ref<InstanceType<typeof HeroCreateStep> | null>(null)
const selectedId = ref('')
const redrawPortrait = ref(false)
const step = ref<Step>('adventure')
const newSheet = ref<Partial<HeroPreset> | null>(null)
const creating = ref(false)
/** The Details view of the selected hero is open (over the tiles of the current step). */
const showDetails = ref(false)
const allHeroes = computed<HeroCard[]>(() => props.choices?.heroes ?? [])
const prepared = computed(() => allHeroes.value.filter((hero) => hero.source !== 'library'))
const own = computed(() => allHeroes.value.filter((hero) => hero.source === 'library'))
const canCreate = computed(() => Boolean(props.choices?.can_create))
const sources = computed(() => props.choices?.hero_sources ?? (props.choices?.allow_library ? 'both' : 'adventure'))
const heroes = computed<HeroCard[]>(() => (step.value === 'library' ? own.value : step.value === 'adventure' ? prepared.value : []))
const knownTags = computed(() => new Set(props.choices?.known_tags ?? []))
const isCreating = computed(() => step.value === 'create')
const selected = computed(() =>
  isCreating.value ? (createRef.value?.card ?? null) : (heroes.value.find((hero) => hero.id === selectedId.value) ?? null),
)
const playable = computed(() => props.choices?.playable !== false)
const canRedraw = computed(() => Boolean(props.choices?.portrait_redraw && !isCreating.value && selected.value?.source === 'library'))
const showNewTile = computed(() => step.value === 'library' && canCreate.value)
const tileCount = computed(() => heroes.value.length + (showNewTile.value ? 1 : 0))
const layout = computed(() => LAYOUTS.find((entry) => tileCount.value <= entry.max) ?? LAYOUTS[LAYOUTS.length - 1])
const firstStep = computed<Step>(() => {
  if (sources.value === 'both') return 'sources'
  if (sources.value === 'library') return own.value.length || !canCreate.value ? 'library' : 'create'
  return 'adventure'
})
const canGoBack = computed(() => showDetails.value || step.value !== firstStep.value)
const confirmLabel = computed(() => {
  if (props.isStarting) return props.progressLabel || 'Starting...'
  if (isCreating.value) return `Create and play${newSheet.value?.name ? ` as ${newSheet.value.name}` : ''}`
  return `Play as ${selected.value?.name ?? 'hero'}`
})
const canConfirm = computed(() => !props.isStarting && !creating.value && (isCreating.value ? Boolean(newSheet.value) : Boolean(selectedId.value)))

const theme = computed(() => (props.choices?.ui_theme ?? null) as AdventureUiTheme | null)
const activeSkin = computed(() => resolveSkin('auto', theme.value, props.choices?.adventure_tone))
const skinStyle = computed((): Record<string, string> => {
  const accent = resolveAccent('auto', theme.value)
  return accent ? { '--tw-accent': accent, '--tw-accent-soft': accent } : {}
})

/** Shows a step and preselects its hero (the adventure's preselected one, else the first). */
async function goTo(next: Step): Promise<void> {
  step.value = next
  showDetails.value = false
  newSheet.value = null
  redrawPortrait.value = false
  const list = next === 'library' ? own.value : next === 'adventure' ? prepared.value : []
  const preferred = list.find((hero) => hero.id === props.choices?.default_hero_id)
  selectedId.value = (preferred ?? list[0])?.id ?? ''
  await nextTick()
  focusSelected()
}

/** Own characters without any yet go straight to the new character. */
function pickSource(kind: HeroSourceKind): void {
  void goTo(kind === 'library' && !own.value.length && canCreate.value ? 'create' : kind)
}

/** Selects the hero and shows everything about it; Play stays available. */
function openDetails(heroId: string): void {
  selectedId.value = heroId
  showDetails.value = true
}

async function closeDetails(): Promise<void> {
  showDetails.value = false
  await nextTick()
  focusSelected()
}

function goBack(): void {
  if (showDetails.value) {
    void closeDetails()
    return
  }
  void goTo(step.value === 'create' && own.value.length ? 'library' : firstStep.value)
}

watch(
  () => [props.isOpen, props.choices] as const,
  ([open, choices]) => {
    if (!open || !choices) return
    void goTo(firstStep.value)
  },
  { immediate: true },
)

function focusSelected(): void {
  const target = step.value === 'create' ? '#hero-create-prompt' : step.value === 'sources' ? '.tw-hero-source' : '.tw-hero-pick.is-selected'
  dialogRef.value?.querySelector<HTMLElement>(target)?.focus()
}

function onConfirm(): void {
  if (!canConfirm.value) return
  const redraw = canRedraw.value && redrawPortrait.value
  if (isCreating.value && newSheet.value) emit('create', newSheet.value, createRef.value?.portrait ?? null)
  else emit('confirm', selectedId.value, redraw)
}

function moveSelection(step: number): void {
  const list = heroes.value
  if (!list.length) return
  const index = list.findIndex((hero) => hero.id === selectedId.value)
  selectedId.value = list[(index + step + list.length) % list.length].id
  void nextTick(focusSelected)
}

function trapFocus(event: KeyboardEvent): void {
  const focusable = dialogRef.value?.querySelectorAll<HTMLElement>(
    'button:not([disabled]):not([tabindex="-1"]), input:not([disabled])',
  )
  if (!focusable?.length) return
  const first = focusable[0]
  const last = focusable[focusable.length - 1]
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}

const KEY_ACTIONS: Record<string, (event: KeyboardEvent) => void> = {
  Escape: () => emit('close'),
  Tab: trapFocus,
  ArrowRight: () => moveSelection(1),
  ArrowDown: () => moveSelection(1),
  ArrowLeft: () => moveSelection(-1),
  ArrowUp: () => moveSelection(-1),
}

function onKeydown(event: KeyboardEvent): void {
  if (!props.isOpen || !props.choices) return
  if (event.key === 'Escape' && canGoBack.value) {
    event.preventDefault()
    goBack()
    return
  }
  const onRadio = (event.target as HTMLElement | null)?.getAttribute('role') === 'radio'
  if (event.key.startsWith('Arrow') && !onRadio) return
  if (event.key === 'Enter' && onRadio) {
    event.preventDefault()
    onConfirm()
    return
  }
  const action = KEY_ACTIONS[event.key]
  if (!action) return
  if (event.key !== 'Tab') event.preventDefault()
  action(event)
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
</script>

<template>
  <Teleport to="body">
    <Transition
      enter-active-class="transition duration-300 ease-out"
      enter-from-class="opacity-0"
      leave-active-class="transition duration-200 ease-in"
      leave-to-class="opacity-0"
    >
      <div
        v-if="props.isOpen && props.choices"
        class="tw-skin tw-dialog-backdrop fixed inset-0 z-[230] flex items-center justify-center p-2 sm:p-4"
        :data-skin="activeSkin"
        :style="skinStyle"
        @click.self="emit('close')"
      >
        <div
          ref="dialogRef"
          class="tw-dialog tw-hero-pick-frame flex flex-col overflow-hidden"
          role="dialog"
          aria-modal="true"
          aria-labelledby="hero-select-title"
        >
          <div class="tw-dialog-header shrink-0 px-5 py-4 sm:px-6 sm:py-5 flex items-start justify-between gap-4">
            <div class="min-w-0">
              <div class="tw-dialog-eyebrow text-xs truncate">{{ props.adventureTitle }}</div>
              <h3 id="hero-select-title" class="tw-dialog-title text-2xl sm:text-3xl mt-1 flex items-center gap-2">
                <button v-if="canGoBack" type="button" class="tw-dialog-icon-button p-1" aria-label="Back" @click="goBack">
                  <ArrowLeft class="w-5 h-5" />
                </button>
                <span>{{ showDetails && selected ? selected.name : playable || step !== 'adventure' ? TITLES[step] : 'No playable character' }}</span>
              </h3>
              <p v-if="showDetails" class="tw-muted text-sm mt-1">Everything this hero brings into the adventure.</p>
              <p v-else-if="!playable && step !== 'library' && step !== 'create'" class="tw-hero-pick-alert text-sm mt-2" role="alert">{{ props.choices.no_characters_message }}</p>
              <p v-else-if="step === 'adventure'" class="tw-muted text-sm mt-1">Every hero brings their own equipment and skills.</p>
              <p v-else-if="step === 'library'" class="tw-muted text-sm mt-1">Your own characters, fitted to this adventure's limits.</p>
            </div>
            <button type="button" class="tw-dialog-icon-button p-2 shrink-0" aria-label="Close" @click="emit('close')">
              <X class="w-5 h-5" />
            </button>
          </div>

          <div class="tw-dialog-scroll flex-1 min-h-0 overflow-y-auto p-4 sm:p-6">
            <HeroSourceStep v-if="step === 'sources'" :prepared="prepared" :own="own" @pick="pickSource" />
            <HeroCreateStep
              v-else-if="step === 'create' && templateId"
              ref="createRef"
              :template-id="templateId"
              :known-tags="knownTags"
              :locked="props.isStarting"
              :can-draw-portrait="Boolean(props.choices?.can_draw_portrait)"
              @change="newSheet = $event"
              @busy="creating = $event"
            />
            <HeroDetailView v-else-if="showDetails && selected" :hero="selected" :known-tags="knownTags" />
            <div
              v-else
              class="tw-hero-pick-grid grid-cols-1"
              :class="layout.cols"
              :data-fill="layout.fill ? '' : undefined"
              role="radiogroup"
              aria-labelledby="hero-select-title"
            >
              <HeroPickCard
                v-for="hero in heroes"
                :key="hero.id"
                :hero="hero"
                :size="layout.size"
                :selected="hero.id === selectedId"
                :known-tags="knownTags"
                @select="selectedId = hero.id"
                @confirm="onConfirm"
                @details="openDetails(hero.id)"
              />
              <button v-if="showNewTile" type="button" class="tw-hero-pick tw-hero-pick-new" :data-size="layout.size" @click="goTo('create')">
                <Plus class="w-8 h-8" aria-hidden="true" />
                <span class="tw-dialog-title text-lg">New character</span>
                <span class="tw-muted text-sm">Describe a hero and let the AI write it.</span>
              </button>
            </div>
          </div>

          <div v-if="step !== 'sources'" class="tw-dialog-header tw-dialog-divider shrink-0 border-t px-5 py-4 sm:px-6 flex flex-col lg:flex-row lg:items-center gap-4">
            <dl v-if="selected && !showDetails && !isCreating" class="flex flex-wrap gap-2 flex-1" :aria-label="`${selected.name}: vitals and attributes`">
              <div v-for="stat in HERO_STATS" :key="stat.key" class="tw-hero-pick-stat">
                <dt class="tw-muted text-[11px] font-bold">{{ stat.label }}</dt>
                <dd class="tw-dialog-title text-base">
                  {{ statValue(selected, stat.key) }}
                  <s v-if="originalValue(selected, stat.key) !== null" class="tw-muted text-xs" :aria-label="`was ${originalValue(selected, stat.key)}`">{{ originalValue(selected, stat.key) }}</s>
                </dd>
              </div>
            </dl>
            <label v-if="canRedraw" class="tw-hero-pick-redraw flex items-center gap-2 text-sm shrink-0">
              <input v-model="redrawPortrait" type="checkbox" class="tw-hero-pick-checkbox" />
              <span>Redraw portrait in this adventure's style</span>
            </label>
            <div class="flex gap-3 justify-end shrink-0">
              <button type="button" class="tw-dialog-button tw-dialog-button--ghost" :disabled="props.isStarting" @click="emit('close')">
                Cancel
              </button>
              <button type="button" class="tw-dialog-button" :disabled="!canConfirm" @click="onConfirm">
                <span v-if="props.isStarting" class="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin"></span>
                <span>{{ confirmLabel }}</span>
                <ArrowRight v-if="!props.isStarting" class="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
