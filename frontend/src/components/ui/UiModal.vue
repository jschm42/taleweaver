<script setup lang="ts">
import { computed, ref, toRef, useId } from 'vue'
import { X } from 'lucide-vue-next'
import { useFocusTrap } from '@/components/ui/focusTrap'
import UiIconButton from '@/components/ui/UiIconButton.vue'

/**
 * Dialog for short tasks and questions. Teleported to <body>, traps focus, closes on Esc
 * and with its buttons, never on a backdrop click: a stray click must not discard input (it
 * does not even take the focus from the field). For entity editing use a full page.
 * The panel is limited to the visible area, not to `100vh`: on phones that is taller than the
 * screen while the browser's address bar is shown.
 * A docked side column (`--wb-aside-width`, the editor's assistant) stays uncovered.
 */
const open = defineModel<boolean>('open', { default: false })

const props = withDefaults(
  defineProps<{
    title: string
    description?: string
    size?: 'sm' | 'md' | 'lg' | 'xl'
    /** No close on Esc or X (e.g. while saving). */
    persistent?: boolean
    /** Use alertdialog semantics (questions that need an answer). */
    alert?: boolean
    /** Opened from a fullscreen editor, which lies above ordinary dialogs. */
    aboveFullscreen?: boolean
  }>(),
  { description: '', size: 'md', persistent: false, alert: false, aboveFullscreen: false },
)

const emit = defineEmits<{ close: [] }>()

const panel = ref<HTMLElement | null>(null)
const titleId = `modal-${useId()}`
const descriptionId = `${titleId}-description`

const SIZE_CLASS = { sm: 'max-w-md', md: 'max-w-xl', lg: 'max-w-3xl', xl: 'max-w-4xl' }
const panelClass = computed(() => SIZE_CLASS[props.size])

function requestClose(): void {
  if (props.persistent) {
    return
  }
  open.value = false
  emit('close')
}

useFocusTrap(panel, toRef(() => open.value), { onEscape: requestClose })
</script>

<template>
  <Teleport to="body">
    <Transition
      enter-active-class="transition duration-150 ease-out"
      enter-from-class="opacity-0"
      leave-active-class="transition duration-100 ease-in"
      leave-to-class="opacity-0"
    >
      <div v-if="open" :class="['fixed inset-y-0 left-0 right-[var(--wb-aside-width,0px)] flex items-center justify-center p-4 max-sm:p-2 font-wb', aboveFullscreen ? 'z-[10000]' : 'z-[200]']">
        <div class="absolute inset-0 bg-black/60" aria-hidden="true" @mousedown.prevent />
        <div
          ref="panel"
          :role="alert ? 'alertdialog' : 'dialog'"
          aria-modal="true"
          :aria-labelledby="titleId"
          :aria-describedby="description ? descriptionId : undefined"
          tabindex="-1"
          :class="[
            'relative w-full max-h-full flex flex-col rounded-xl bg-wb-overlay border border-wb-line-strong shadow-wb-float focus:outline-none',
            panelClass,
          ]"
        >
          <header class="flex items-start justify-between gap-4 px-5 pt-5 pb-3 max-sm:px-4 max-sm:pt-4 [@media(max-height:480px)]:pt-3 [@media(max-height:480px)]:pb-2">
            <div class="min-w-0">
              <h2 :id="titleId" class="wb-heading">{{ title }}</h2>
              <p v-if="description" :id="descriptionId" class="wb-hint mt-1">{{ description }}</p>
            </div>
            <UiIconButton v-if="!persistent" :icon="X" label="Close" size="sm" class="-mr-1 -mt-1 max-sm:!h-10 max-sm:!w-10 max-sm:-mr-2 max-sm:-mt-2" @click="requestClose" />
          </header>
          <div class="min-h-0 px-5 pb-5 max-sm:px-4 overflow-y-auto overscroll-contain wb-body text-wb-body">
            <slot />
          </div>
          <footer v-if="$slots.footer" class="flex items-center justify-end gap-2 px-5 py-3 max-sm:px-4 [@media(max-height:480px)]:py-2 border-t border-wb-line">
            <slot name="footer" />
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
