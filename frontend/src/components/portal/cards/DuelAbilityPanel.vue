<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { Shield, Sparkles, Swords, X } from 'lucide-vue-next'
import CardRulesText from '@/components/cards/CardRulesText.vue'
import type { CardDefinition, DuelAction, FighterInstance } from '@/types/cards'
import { describeKeywords } from '@/utils/cardGlossary'
import type { FighterAbility } from '@/utils/duelActions'
import { getImageUrl, hasRenderableImagePath } from '@/utils/game_icons'

/** All abilities of an own fighter; the usable ones start a move. */
const props = defineProps<{
  fighter: FighterInstance
  card: CardDefinition | undefined
  abilities: FighterAbility[]
  /** Puts the fighter into a block or takes it out; null when it cannot now. */
  stance: DuelAction | null
}>()

const emit = defineEmits<{
  use: [ability: FighterAbility]
  stance: [action: DuelAction]
  inspect: []
  close: []
}>()

const panel = ref<HTMLElement | null>(null)
let opener: HTMLElement | null = null

const artUrl = computed(() => {
  const raw = props.card?.image_url
  return raw && hasRenderableImagePath(raw) ? getImageUrl(raw) : null
})
const activatable = computed(() => props.abilities.filter((item) => item.activatable))
const passive = computed(() => props.abilities.filter((item) => !item.activatable))
const keywords = computed(() => describeKeywords(props.fighter.keywords))

function buttons(): HTMLButtonElement[] {
  return [...(panel.value?.querySelectorAll<HTMLButtonElement>('button:not(:disabled)') ?? [])]
}

function trapFocus(event: KeyboardEvent): void {
  const all = buttons()
  const edge = event.shiftKey ? all[0] : all[all.length - 1]
  if (document.activeElement !== edge) return
  event.preventDefault()
  const next = event.shiftKey ? all[all.length - 1] : all[0]
  next?.focus()
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') emit('close')
  if (event.key === 'Tab') trapFocus(event)
}

onMounted(() => {
  opener = document.activeElement as HTMLElement | null
  buttons()[0]?.focus()
  document.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown)
  opener?.focus()
})
</script>

<template>
  <Teleport to="body">
    <div
      class="fixed inset-0 z-[230] flex items-center justify-center bg-slate-950/60 p-4"
      role="dialog"
      aria-modal="true"
      :aria-label="`Abilities of ${fighter.name}`"
      @click.self="emit('close')"
    >
      <div
        ref="panel"
        class="flex max-h-[85vh] w-full max-w-lg flex-col overflow-y-auto rounded-2xl border border-fuchsia-400/60 bg-slate-950 p-5 text-slate-100 shadow-2xl"
      >
        <div class="flex items-center gap-3">
          <img v-if="artUrl" :src="artUrl" alt="" class="h-20 w-14 shrink-0 rounded-md object-cover object-top" />
          <div class="min-w-0 flex-1">
            <h3 class="truncate text-lg font-bold text-white">{{ fighter.name }}</h3>
            <p class="text-sm text-slate-400">Choose an ability, then the dice and the target on the board.</p>
          </div>
          <button
            type="button"
            class="order-last inline-flex h-8 w-8 shrink-0 items-center justify-center self-start rounded-md border border-slate-700/80 bg-slate-900 text-slate-300 transition-colors hover:border-slate-500 hover:text-white"
            aria-label="Close abilities"
            @click="emit('close')"
          >
            <X class="h-4 w-4" />
          </button>
        </div>

        <ul class="mt-4 space-y-2">
          <li v-for="item in activatable" :key="item.key">
            <button
              type="button"
              class="flex w-full items-start gap-2.5 rounded-xl border border-fuchsia-400/60 bg-fuchsia-500/15 px-3 py-2.5 text-left text-sm transition-colors hover:bg-fuchsia-500/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-fuchsia-300 disabled:cursor-not-allowed disabled:border-slate-700 disabled:bg-slate-900 disabled:text-slate-400"
              :disabled="item.actions.length === 0"
              @click="emit('use', item)"
            >
              <Sparkles class="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                <CardRulesText :abilities="[item.ability]" />
                <span v-if="item.actions.length === 0" class="block text-xs">Not possible right now.</span>
              </span>
            </button>
          </li>
        </ul>

        <template v-if="passive.length > 0 || keywords.length > 0">
          <h4 class="mt-4 text-sm font-semibold text-slate-300">Works on its own</h4>
          <ul class="mt-1 space-y-1 text-sm text-slate-400">
            <li v-for="item in passive" :key="item.key"><CardRulesText :abilities="[item.ability]" /></li>
            <li v-for="item in keywords" :key="item.label">
              <strong class="text-slate-300">{{ item.label }}:</strong> {{ item.description }}
            </li>
          </ul>
        </template>

        <div class="mt-4 flex flex-wrap gap-2 border-t border-slate-800 pt-3">
          <button
            v-if="stance"
            type="button"
            class="inline-flex items-center gap-1.5 rounded-md border border-sky-400/50 bg-sky-500/15 px-3 py-1.5 text-sm hover:bg-sky-500/30"
            @click="emit('stance', stance)"
          >
            <component :is="stance.kind === 'block' ? Shield : Swords" class="h-4 w-4" aria-hidden="true" />
            {{ stance.kind === 'block' ? 'Block instead of attacking' : 'Attack instead of blocking' }}
          </button>
          <button
            type="button"
            class="rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm text-slate-300 hover:border-slate-500 hover:text-white"
            @click="emit('inspect')"
          >
            Show card
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>
