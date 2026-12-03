<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ArrowRight, UserRound, X } from 'lucide-vue-next'
import type { HeroAttributes, HeroCard, HeroChoices } from '@/types/heroes'

const props = defineProps<{
  isOpen: boolean
  adventureTitle: string
  choices: HeroChoices | null
  isStarting?: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'confirm', heroId: string): void
}>()

const ATTRIBUTE_LABELS: { key: keyof HeroAttributes; label: string }[] = [
  { key: 'strength', label: 'STR' },
  { key: 'dexterity', label: 'DEX' },
  { key: 'intelligence', label: 'INT' },
  { key: 'wisdom', label: 'WIS' },
  { key: 'charisma', label: 'CHA' },
  { key: 'armor_class', label: 'AC' },
]

const selectedId = ref('')
const heroes = computed<HeroCard[]>(() => props.choices?.heroes ?? [])
const knownTags = computed(() => new Set(props.choices?.known_tags ?? []))
const selected = computed(() => heroes.value.find((hero) => hero.id === selectedId.value) ?? null)

watch(
  () => [props.isOpen, props.choices] as const,
  ([open, choices]) => {
    if (open && choices) selectedId.value = choices.default_hero_id || choices.heroes[0]?.id || ''
  },
  { immediate: true },
)

function onConfirm(): void {
  if (!selectedId.value || props.isStarting) return
  emit('confirm', selectedId.value)
}

function onKeydown(event: KeyboardEvent): void {
  if (!props.isOpen) return
  if (event.key === 'Escape') emit('close')
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
</script>

<template>
  <Transition
    enter-active-class="transition duration-200 ease-out"
    enter-from-class="opacity-0 scale-95"
    enter-to-class="opacity-100 scale-100"
    leave-active-class="transition duration-150 ease-in"
    leave-from-class="opacity-100 scale-100"
    leave-to-class="opacity-0 scale-95"
  >
    <div
      v-if="props.isOpen && props.choices"
      class="fixed inset-0 z-[230] flex items-center justify-center bg-black/80 backdrop-blur-md p-4 overflow-y-auto"
      @click.self="emit('close')"
    >
      <div
        class="w-full max-w-4xl rounded-2xl bg-slate-900/95 border border-white/10 shadow-[0_20px_60px_rgba(0,0,0,0.8)] overflow-hidden font-ui"
        role="dialog"
        aria-modal="true"
        aria-labelledby="hero-select-title"
      >
        <div class="px-6 py-5 border-b border-white/10 flex items-start justify-between gap-4">
          <div>
            <h3 id="hero-select-title" class="text-lg font-bold text-white font-display">Choose your hero</h3>
            <p class="text-sm text-slate-400 mt-0.5">
              Who plays <span class="text-slate-200">{{ props.adventureTitle }}</span>? Every hero starts with the adventure's starting kit.
            </p>
          </div>
          <button
            type="button"
            class="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 transition-colors"
            aria-label="Close"
            @click="emit('close')"
          >
            <X class="w-4 h-4" />
          </button>
        </div>

        <div class="p-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3" role="radiogroup" aria-label="Heroes">
          <button
            v-for="hero in heroes"
            :key="hero.id"
            type="button"
            role="radio"
            :aria-checked="hero.id === selectedId"
            class="text-left rounded-xl border p-3 flex gap-3 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-400"
            :class="hero.id === selectedId ? 'border-amber-400/70 bg-amber-500/10' : 'border-white/10 bg-white/5 hover:bg-white/10'"
            @click="selectedId = hero.id"
            @dblclick="onConfirm"
          >
            <div class="w-20 h-28 shrink-0 rounded-lg overflow-hidden bg-black/40 flex items-center justify-center">
              <img v-if="hero.profile_image" :src="hero.profile_image" :alt="hero.name" class="w-full h-full object-cover" />
              <UserRound v-else class="w-8 h-8 text-slate-500" />
            </div>
            <div class="min-w-0 flex-1">
              <p class="text-base font-bold text-white truncate">{{ hero.name }}</p>
              <p v-if="hero.role" class="text-sm text-amber-200/80 truncate">{{ hero.role }}</p>
              <p v-if="hero.teaser" class="text-sm text-slate-300 mt-1 line-clamp-3">{{ hero.teaser }}</p>
              <div v-if="hero.tags.length" class="flex flex-wrap gap-1 mt-2">
                <span
                  v-for="tag in hero.tags"
                  :key="tag"
                  class="px-1.5 py-0.5 rounded-md text-xs border"
                  :class="knownTags.has(tag) ? 'border-amber-400/50 text-amber-200' : 'border-white/10 text-slate-400'"
                >{{ tag }}</span>
              </div>
            </div>
          </button>
        </div>

        <div v-if="selected" class="px-6 pb-4">
          <dl class="grid grid-cols-3 sm:grid-cols-6 gap-2 text-center">
            <div v-for="attribute in ATTRIBUTE_LABELS" :key="attribute.key" class="rounded-lg bg-white/5 py-1.5">
              <dt class="text-xs text-slate-400">{{ attribute.label }}</dt>
              <dd class="text-sm font-bold text-white">{{ selected.attributes[attribute.key] ?? '–' }}</dd>
            </div>
          </dl>
          <p v-if="selected.description" class="text-sm text-slate-300 mt-3 line-clamp-4">{{ selected.description }}</p>
        </div>

        <div class="px-6 py-4 border-t border-white/10 flex flex-col sm:flex-row sm:justify-end gap-3">
          <button
            type="button"
            class="px-4 py-2 rounded-lg border border-white/15 text-slate-300 text-sm font-bold hover:bg-white/5 transition-colors disabled:opacity-50"
            :disabled="props.isStarting"
            @click="emit('close')"
          >
            Cancel
          </button>
          <button
            type="button"
            class="px-4 py-2 rounded-lg bg-amber-500/20 border border-amber-500/40 text-amber-100 text-sm font-bold hover:bg-amber-500/30 transition-colors disabled:opacity-50 flex items-center justify-center gap-2"
            :disabled="props.isStarting || !selectedId"
            @click="onConfirm"
          >
            <span v-if="props.isStarting" class="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin"></span>
            <span>{{ props.isStarting ? 'Starting...' : `Play as ${selected?.name ?? 'hero'}` }}</span>
            <ArrowRight v-if="!props.isStarting" class="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  </Transition>
</template>
