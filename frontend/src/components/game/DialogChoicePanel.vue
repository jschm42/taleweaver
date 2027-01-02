<script setup lang="ts">
import { ref, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { BookOpen } from 'lucide-vue-next'
import CheckOddsLine from '@/components/game/checks/CheckOddsLine.vue'
import CheckRoll from '@/components/game/checks/CheckRoll.vue'
import BubbleTranslationBlock from '@/components/game/immersive/BubbleTranslationBlock.vue'
import { useReadingHelp } from '@/composables/useReadingHelp'
import { useGameSocket } from '@/composables/useGameSocket'
import type { CheckResult, PendingDialog } from '@/types'
import { renderChoiceHtml } from '@/utils/codeMarkup'

/**
 * Choice dialog opened by an adventure script (tw.dialog.choose), shown inline at the end of
 * the story feed. It cannot be dismissed: the story only continues once the player picks one
 * of the options. A question somebody asks is their speech panel above this one (`dialog.line`).
 */
const props = defineProps<{
  open: boolean
  dialog: PendingDialog | null
  busy?: boolean
  errorMessage?: string
  /** The dice decided: shown before the story goes on. */
  roll?: CheckResult | null
}>()

const emit = defineEmits<{
  choose: [index: number]
  rolled: []
}>()

const focusedIndex = ref(0)
const selectedOptionIndex = ref<number | null>(null)
const panelRef = ref<HTMLElement | null>(null)
const wordInspectMode = ref(false)

const { readingHelpEnabled, handleBubbleTap, getBubbleTranslation, hideBubbleTranslation } = useReadingHelp()
const { language: storyLanguage } = useGameSocket()

const promptKey = computed(() => `choice-prompt-${props.dialog?.id ?? 'active'}`)
function optionKey(index: number): string {
  return `choice-opt-${props.dialog?.id ?? 'active'}-${index}`
}

const scrollIntoView = (): void => {
  nextTick(() => panelRef.value?.scrollIntoView({ block: 'end', behavior: 'smooth' }))
}

watch(
  () => props.dialog?.id,
  () => {
    focusedIndex.value = 0
    selectedOptionIndex.value = null
    wordInspectMode.value = false
    scrollIntoView()
  }
)

watch(
  () => props.open,
  isOpen => {
    if (isOpen) scrollIntoView()
  }
)

watch(
  () => props.roll,
  roll => {
    if (roll) scrollIntoView()
  }
)

watch(
  () => props.busy,
  isBusy => {
    if (!isBusy) {
      selectedOptionIndex.value = null
    }
  }
)

const onOptionClick = (event: MouseEvent, index: number, label: string): void => {
  if (readingHelpEnabled.value && wordInspectMode.value) {
    handleBubbleTap(event, optionKey(index), label, storyLanguage.value)
    return
  }
  choose(index)
}

const choose = (index: number): void => {
  if (props.busy || props.dialog?.options.find(option => option.index === index)?.locked) return
  selectedOptionIndex.value = index
  emit('choose', index)
}

const isTypingTarget = (target: EventTarget | null): boolean => {
  const element = target as HTMLElement | null
  return (
    !!element &&
    (element.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(element.tagName))
  )
}

const onKeyDown = (event: KeyboardEvent): void => {
  const options = props.dialog?.options || []
  if (!props.open || !options.length || props.busy || isTypingTarget(event.target)) return

  const handled = ['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp', 'Enter', ' ']
  const digit = Number.parseInt(event.key, 10)
  const isDigit = digit >= 1 && digit <= options.length
  if (!handled.includes(event.key) && !isDigit) return

  event.preventDefault()
  event.stopPropagation()

  if (isDigit) {
    choose(options[digit - 1].index)
    return
  }
  if (event.key === 'ArrowRight' || event.key === 'ArrowDown') {
    focusedIndex.value = (focusedIndex.value + 1) % options.length
    return
  }
  if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') {
    focusedIndex.value = (focusedIndex.value - 1 + options.length) % options.length
    return
  }
  choose(options[focusedIndex.value].index)
}

onMounted(() => {
  window.addEventListener('keydown', onKeyDown, { capture: true })
  if (props.open) scrollIntoView()
})
onBeforeUnmount(() => window.removeEventListener('keydown', onKeyDown, { capture: true }))
</script>

<template>
  <Transition name="dlg-slide">
    <div
      v-if="open && dialog"
      ref="panelRef"
      class="tw-choice relative w-full max-w-2xl shrink-0"
      aria-live="polite"
    >
      <section class="tw-narration space-y-3">
        <div class="flex items-center justify-between gap-2">
          <span class="tw-narration-label">{{ (!dialog.line && dialog.speaker) || 'Your choice' }}</span>
          <button
            v-if="readingHelpEnabled"
            type="button"
            class="inline-flex min-h-[32px] items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider transition-colors cursor-pointer"
            :class="
              wordInspectMode
                ? 'border-amber-400/70 bg-amber-500/20 text-amber-200'
                : 'border-white/15 bg-white/5 text-slate-300 hover:bg-white/10'
            "
            :aria-pressed="wordInspectMode"
            title="Toggle word lookup on choice options"
            @click="wordInspectMode = !wordInspectMode"
          >
            <BookOpen class="h-3 w-3" />
            <span>{{ wordInspectMode ? 'Tap words: ON' : 'Tap words' }}</span>
          </button>
        </div>

        <div
          v-if="!dialog.line"
          class="tw-choice-prompt"
          :class="{ 'cursor-text': readingHelpEnabled }"
          @click="handleBubbleTap($event, promptKey, dialog.prompt || 'What do you do?', storyLanguage)"
        >
          <div v-html="renderChoiceHtml(dialog.prompt || 'What do you do?')"></div>
          <BubbleTranslationBlock
            v-if="getBubbleTranslation(promptKey)"
            :text="getBubbleTranslation(promptKey)!.text"
            :language="getBubbleTranslation(promptKey)!.language"
            @close="hideBubbleTranslation(promptKey)"
          />
        </div>

        <div class="space-y-2">
          <button
            v-for="(option, idx) in dialog.options"
            :key="option.index"
            type="button"
            :disabled="busy || (option.locked && !wordInspectMode)"
            class="tw-choice-option"
            :class="{
              'is-selected': busy && selectedOptionIndex === option.index,
              'is-locked-out': option.locked || (busy && selectedOptionIndex !== option.index),
              'is-focused': !busy && focusedIndex === idx
            }"
            @click="onOptionClick($event, option.index, option.label)"
            @mouseenter="!busy && (focusedIndex = idx)"
          >
            <span class="tw-choice-number">{{ idx + 1 }}</span>
            <span class="flex-1 min-w-0 text-left">
              <span
                class="tw-choice-label block"
                v-html="renderChoiceHtml(option.label)"
              ></span>
              <BubbleTranslationBlock
                v-if="getBubbleTranslation(optionKey(option.index))"
                :text="getBubbleTranslation(optionKey(option.index))!.text"
                :language="getBubbleTranslation(optionKey(option.index))!.language"
                @close="hideBubbleTranslation(optionKey(option.index))"
              />
            </span>
            <CheckOddsLine v-if="option.check" :check="option.check" :locked="option.locked" />
            <i
              v-if="busy && !roll && selectedOptionIndex === option.index"
              class="ra ra-hourglass text-xs animate-spin opacity-80 text-accent"
            ></i>
          </button>
        </div>

        <CheckRoll v-if="roll" :check="roll" @done="emit('rolled')" />

        <p v-if="errorMessage" class="tw-choice-error">{{ errorMessage }}</p>

        <p v-if="!roll" class="tw-choice-hint">
          Press <kbd>1</kbd>–<kbd>{{ dialog.options.length }}</kbd> or use <kbd>↑ ↓</kbd> and
          <kbd>Enter</kbd>
        </p>
      </section>
    </div>
  </Transition>
</template>

<style scoped>
.dlg-slide-enter-active {
  transition:
    opacity 0.25s ease,
    transform 0.25s ease;
}
.dlg-slide-leave-active {
  transition:
    opacity 0.15s ease,
    transform 0.15s ease;
}
.dlg-slide-enter-from {
  opacity: 0;
  transform: translateY(12px);
}
.dlg-slide-leave-to {
  opacity: 0;
  transform: translateY(4px);
}
</style>
