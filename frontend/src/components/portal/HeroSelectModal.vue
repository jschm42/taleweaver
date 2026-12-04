<script setup lang="ts">
/**
 * Hero selection when a session starts (docs/specs/selectable_protagonists.md). Wears the
 * adventure's dialog skin (no session skin exists yet) and sizes the hero posters by how many
 * heroes are offered. Arrow keys move the selection, Enter starts, Esc closes.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ArrowRight, X } from 'lucide-vue-next'
import type { HeroAttributes, HeroCard, HeroChoices } from '@/types/heroes'
import { resolveAccent, resolveSkin, type AdventureUiTheme } from '@/skins/skinRegistry'
import HeroPickCard, { type HeroPickSize } from './HeroPickCard.vue'

const props = defineProps<{
  isOpen: boolean
  adventureTitle: string
  choices: HeroChoices | null
  isStarting?: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'confirm', heroId: string, redrawPortrait: boolean): void
}>()

const STATS: { key: keyof HeroAttributes | 'hp' | 'stamina' | 'mana'; label: string }[] = [
  { key: 'hp', label: 'HP' },
  { key: 'stamina', label: 'STA' },
  { key: 'mana', label: 'MP' },
  { key: 'strength', label: 'STR' },
  { key: 'dexterity', label: 'DEX' },
  { key: 'intelligence', label: 'INT' },
  { key: 'wisdom', label: 'WIS' },
  { key: 'charisma', label: 'CHA' },
  { key: 'armor_class', label: 'AC' },
]

/** Few heroes get big posters; the grid fills two rows before the cards shrink further. */
const LAYOUTS: { max: number; size: HeroPickSize; cols: string; fill: boolean }[] = [
  { max: 2, size: 'xl', cols: 'md:grid-cols-2', fill: true },
  { max: 3, size: 'lg', cols: 'sm:grid-cols-3', fill: true },
  { max: 4, size: 'md', cols: 'sm:grid-cols-2 lg:grid-cols-4', fill: false },
  { max: 6, size: 'sm', cols: 'sm:grid-cols-2 lg:grid-cols-3', fill: false },
  { max: Infinity, size: 'xs', cols: 'sm:grid-cols-3 lg:grid-cols-4', fill: false },
]

const dialogRef = ref<HTMLElement | null>(null)
const selectedId = ref('')
const redrawPortrait = ref(false)
const heroes = computed<HeroCard[]>(() => props.choices?.heroes ?? [])
const knownTags = computed(() => new Set(props.choices?.known_tags ?? []))
const selected = computed(() => heroes.value.find((hero) => hero.id === selectedId.value) ?? null)
const playable = computed(() => props.choices?.playable !== false)
const canRedraw = computed(() => Boolean(props.choices?.portrait_redraw && selected.value?.source === 'library'))
const layout = computed(() => LAYOUTS.find((entry) => heroes.value.length <= entry.max) ?? LAYOUTS[LAYOUTS.length - 1])

const theme = computed(() => (props.choices?.ui_theme ?? null) as AdventureUiTheme | null)
const activeSkin = computed(() => resolveSkin('auto', theme.value, props.choices?.adventure_tone))
const skinStyle = computed((): Record<string, string> => {
  const accent = resolveAccent('auto', theme.value)
  return accent ? { '--tw-accent': accent, '--tw-accent-soft': accent } : {}
})

function statValue(hero: HeroCard, key: (typeof STATS)[number]['key']): number | string {
  if (key === 'hp' || key === 'stamina' || key === 'mana') return hero.vitals?.[key] ?? '–'
  return hero.attributes?.[key] ?? '–'
}

/** The library value before the adventure's limits, when they changed it. */
function originalValue(hero: HeroCard, key: string): number | null {
  const value = hero.adjusted?.[key]
  return typeof value === 'number' ? value : null
}

watch(
  () => [props.isOpen, props.choices] as const,
  async ([open, choices]) => {
    if (!open || !choices) return
    selectedId.value = choices.default_hero_id || choices.heroes[0]?.id || ''
    redrawPortrait.value = false
    await nextTick()
    focusSelected()
  },
  { immediate: true },
)

function focusSelected(): void {
  dialogRef.value?.querySelector<HTMLElement>('.tw-hero-pick.is-selected')?.focus()
}

function onConfirm(): void {
  if (!selectedId.value || props.isStarting) return
  emit('confirm', selectedId.value, canRedraw.value && redrawPortrait.value)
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
              <h3 id="hero-select-title" class="tw-dialog-title text-2xl sm:text-3xl mt-1">{{ playable ? 'Choose your hero' : 'No playable character' }}</h3>
              <p v-if="playable" class="tw-muted text-sm mt-1">Every hero brings their own equipment and skills.</p>
              <p v-else class="tw-hero-pick-alert text-sm mt-2" role="alert">{{ props.choices.no_characters_message }}</p>
            </div>
            <button type="button" class="tw-dialog-icon-button p-2 shrink-0" aria-label="Close" @click="emit('close')">
              <X class="w-5 h-5" />
            </button>
          </div>

          <div class="tw-dialog-scroll flex-1 min-h-0 overflow-y-auto p-4 sm:p-6">
            <div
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
              />
            </div>
          </div>

          <div class="tw-dialog-header tw-dialog-divider shrink-0 border-t px-5 py-4 sm:px-6 flex flex-col lg:flex-row lg:items-center gap-4">
            <dl v-if="selected" class="flex flex-wrap gap-2 flex-1" :aria-label="`${selected.name}: vitals and attributes`">
              <div v-for="stat in STATS" :key="stat.key" class="tw-hero-pick-stat">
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
              <button type="button" class="tw-dialog-button" :disabled="props.isStarting || !selectedId" @click="onConfirm">
                <span v-if="props.isStarting" class="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin"></span>
                <span>{{ props.isStarting ? 'Starting...' : `Play as ${selected?.name ?? 'hero'}` }}</span>
                <ArrowRight v-if="!props.isStarting" class="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
