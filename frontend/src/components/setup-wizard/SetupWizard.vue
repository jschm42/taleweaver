<script setup lang="ts">
import { computed, nextTick, ref, toRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { X } from 'lucide-vue-next'
import { api } from '@/composables/useApi'
import { settingsService } from '@/services/settingsService'
import { authState } from '@/store/auth'
import { configState } from '@/store/config'
import type { SetupWizardState } from '@/composables/useApi'
import { ensureDefaultAdventures } from '@/store/defaultAdventures'
import { openRouterState } from '@/store/openRouter'
import {
  closeSetupWizard,
  loadSetupWizard,
  missingSetupAreas,
  resetSetupWizard,
  setupWizardState,
} from '@/store/setupWizard'
import UiButton from '@/components/ui/UiButton.vue'
import UiCheckbox from '@/components/ui/UiCheckbox.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiSpinner from '@/components/ui/UiSpinner.vue'
import { useFocusTrap } from '@/components/ui/focusTrap'
import WizardWelcomeStep from './WizardWelcomeStep.vue'
import WizardKeysStep from './WizardKeysStep.vue'
import WizardOpenRouterStep from './WizardOpenRouterStep.vue'
import WizardLlmStep from './WizardLlmStep.vue'
import WizardVisualsStep from './WizardVisualsStep.vue'
import WizardSpeechStep from './WizardSpeechStep.vue'
import WizardDoneStep from './WizardDoneStep.vue'
import WizardStage from './WizardStage.vue'
import { STEP_LABELS, STEPS_BY_MODE, type SetupMode, type WizardStepHandle, type WizardStepId } from './wizardPresets'

const DEFAULT_ADVENTURE_TITLE = 'The Architect'

interface FirstAdventure {
  id: string
  title: string
}

const router = useRouter()
const stepIndex = ref(0)
const mode = ref<SetupMode>('openrouter')
const dontShowAgain = ref(false)
const isHydrating = ref(false)
const isSaving = ref(false)
const isStarting = ref(false)
const playError = ref('')
const firstAdventure = ref<FirstAdventure | null>(null)
const stepRef = ref<WizardStepHandle | null>(null)

const panel = ref<HTMLElement | null>(null)
const page = ref<HTMLElement | null>(null)

const steps = computed((): WizardStepId[] => STEPS_BY_MODE[mode.value])
const currentStep = computed((): WizardStepId => steps.value[stepIndex.value])
const isFirst = computed((): boolean => stepIndex.value === 0)
const isLast = computed((): boolean => stepIndex.value === steps.value.length - 1)

/** What is already in use; a fresh server starts with the easiest way. */
function initialMode(): SetupMode {
  if (setupWizardState.resumeOpenRouter) return 'openrouter'
  const llm = settingsService.llmForm.value
  if (llm.complex_model_provider === 'ollama') return 'local'
  if (configState.hasLlmConfig && llm.complex_model_provider !== 'openrouter') return 'cloud'
  const keys = Object.keys(settingsService.configuredKeys.value)
  return keys.length === 0 || keys.includes('openrouter') ? 'openrouter' : 'cloud'
}

/** Fresh installs start at Welcome; reopening jumps to the first unfinished area. */
function initialStep(): number {
  if (setupWizardState.resumeOpenRouter) return steps.value.indexOf('openrouter')
  const firstMissing = missingSetupAreas.value[0]
  if (setupWizardState.state === 'pending' || !firstMissing) return 0
  if (firstMissing === 'visuals' && steps.value.includes('visuals')) return steps.value.indexOf('visuals')
  return 1
}

async function hydrate(): Promise<void> {
  isHydrating.value = true
  dontShowAgain.value = false
  playError.value = ''
  const [adventure] = await Promise.all([findFirstAdventure(), settingsService.fetchSettings()])
  firstAdventure.value = adventure
  mode.value = initialMode()
  stepIndex.value = initialStep()
  setupWizardState.resumeOpenRouter = false
  openRouterState.justConnected = false
  isHydrating.value = false
  if (!adventure) {
    void loadFirstAdventure()
  }
}

/** On a new server it is still on its way from the online library; the pages do not wait for it. */
async function loadFirstAdventure(): Promise<void> {
  await ensureDefaultAdventures()
  firstAdventure.value = await findFirstAdventure()
}

function useOpenRouter(): void {
  mode.value = 'openrouter'
  stepIndex.value = steps.value.indexOf('openrouter')
}

async function next(): Promise<void> {
  isSaving.value = true
  const saved = (await stepRef.value?.save?.()) ?? true
  isSaving.value = false
  if (saved) {
    stepIndex.value += 1
  }
}

function skipStep(): void {
  stepIndex.value += 1
}

function back(): void {
  stepIndex.value -= 1
}

async function close(reason: SetupWizardState): Promise<void> {
  await closeSetupWizard(dontShowAgain.value ? 'dismissed' : reason)
}

async function openAdmin(): Promise<void> {
  await close('completed')
  await router.push('/admin')
}

/** The adventure to start with, or null when this library does not contain it. */
async function findFirstAdventure(): Promise<FirstAdventure | null> {
  try {
    const templates = await api.listAdventureTemplates()
    const template = templates.find((entry) => entry.title === DEFAULT_ADVENTURE_TITLE && entry.is_ready)
    return template ? { id: template.template_id, title: template.title } : null
  } catch (error) {
    console.error('[SetupWizard] Looking for the first adventure failed:', error)
    return null
  }
}

async function playFirstAdventure(): Promise<void> {
  const adventure = firstAdventure.value
  if (!adventure) return
  isStarting.value = true
  playError.value = ''
  try {
    const session = await api.startSessionForTemplate(adventure.id)
    await close('completed')
    await router.push({ name: 'game', params: { id: session.game_id }, query: { title: adventure.title, is_new: 'true' } })
  } catch (error) {
    console.error('[SetupWizard] Starting the first adventure failed:', error)
    playError.value = error instanceof Error && error.message ? error.message : 'The adventure could not be started.'
  } finally {
    isStarting.value = false
  }
}

async function openOnlineLibrary(): Promise<void> {
  await close('completed')
  await router.push({ name: 'portal', query: { section: 'templates', library: 'open' } })
}

watch(
  () => [authState.user?.id, configState.isLoaded] as const,
  ([userId, isLoaded]) => {
    if (!userId) {
      resetSetupWizard()
      return
    }
    if (isLoaded) {
      loadSetupWizard()
    }
  },
  { immediate: true },
)

watch(
  () => setupWizardState.isOpen,
  (isOpen) => {
    if (isOpen) {
      hydrate()
    }
  },
)

// Each page starts at its top, and a screen reader hears its heading.
watch(currentStep, async () => {
  await nextTick()
  page.value?.scrollTo({ top: 0 })
  page.value?.focus({ preventScroll: true })
})

useFocusTrap(panel, toRef(() => setupWizardState.isOpen), { onEscape: () => close(isLast.value ? 'completed' : 'skipped') })
</script>

<template>
  <Transition
    enter-active-class="transition-opacity duration-300 ease-out"
    enter-from-class="opacity-0"
    leave-active-class="transition-opacity duration-200 ease-in"
    leave-to-class="opacity-0"
  >
    <div
      v-if="setupWizardState.isOpen"
      ref="panel"
      class="setup-wizard wb-root h-app fixed inset-x-0 top-0 z-[200] flex flex-col bg-wb-canvas font-wb lg:flex-row"
      role="dialog"
      aria-modal="true"
      aria-labelledby="setup-wizard-title"
      tabindex="-1"
    >
      <WizardStage :step="currentStep" class="wizard-stage h-36 shrink-0 sm:h-52 lg:h-full lg:w-2/5" />

      <div class="flex min-h-0 min-w-0 flex-1 flex-col">
        <header class="wizard-header mx-auto w-full max-w-3xl shrink-0 px-4 pb-3 pt-3 sm:px-8 lg:pt-8">
          <div class="flex items-center justify-between gap-4">
            <h2 id="setup-wizard-title" class="wb-subheading">
              Setup
              <span class="wb-hint font-normal">· Step {{ stepIndex + 1 }} of {{ steps.length }}: {{ STEP_LABELS[currentStep] }}</span>
            </h2>
            <UiIconButton :icon="X" label="Close setup" class="max-lg:!h-10 max-lg:!w-10" @click="close(isLast ? 'completed' : 'skipped')" />
          </div>
          <ol class="mt-2 flex gap-1.5" aria-hidden="true">
            <li
              v-for="(step, index) in steps"
              :key="step"
              class="h-1 flex-1 rounded-full transition-colors"
              :class="index <= stepIndex ? 'bg-wb-accent' : 'bg-wb-overlay'"
            />
          </ol>
        </header>

        <div ref="page" tabindex="-1" data-autofocus class="min-h-0 flex-1 overflow-y-auto focus:outline-none">
          <div class="mx-auto w-full max-w-3xl px-4 py-4 sm:px-8 lg:py-8">
            <div v-if="isHydrating" class="flex items-center justify-center gap-3 py-12 wb-body">
              <UiSpinner /> Loading current settings…
            </div>
            <template v-else>
              <WizardWelcomeStep v-if="currentStep === 'welcome'" v-model="mode" :first-adventure="firstAdventure?.title" />
              <WizardOpenRouterStep v-else-if="currentStep === 'openrouter'" ref="stepRef" />
              <WizardKeysStep v-else-if="currentStep === 'keys'" ref="stepRef" :mode="mode" @use-openrouter="useOpenRouter" />
              <WizardLlmStep v-else-if="currentStep === 'llm'" ref="stepRef" :mode="mode" />
              <WizardVisualsStep v-else-if="currentStep === 'visuals'" ref="stepRef" :mode="mode" />
              <WizardSpeechStep v-else-if="currentStep === 'tts'" ref="stepRef" :mode="mode" />
              <WizardDoneStep
                v-else
                :is-starting="isStarting"
                :error="playError"
                :first-adventure="firstAdventure?.title"
                @play="playFirstAdventure"
                @open-library="openOnlineLibrary"
                @open-admin="openAdmin"
              />
              <UiCheckbox v-if="isFirst || isLast" v-model="dontShowAgain" class="mt-6" label="Don't show the setup assistant again" />
            </template>
          </div>
        </div>

        <footer class="shrink-0 border-t border-wb-line">
          <div class="mx-auto flex w-full max-w-3xl items-center justify-between gap-2 px-4 py-3 sm:px-8">
            <UiButton v-if="!isFirst" variant="ghost" class="min-h-10" :disabled="isSaving" @click="back">Back</UiButton>
            <span v-else />
            <div class="flex items-center gap-2">
              <UiButton v-if="!isFirst && !isLast" variant="ghost" class="min-h-10" :disabled="isSaving" @click="skipStep">Skip</UiButton>
              <UiButton v-if="!isLast" variant="primary" class="min-h-10" :loading="isSaving" :disabled="isHydrating" @click="next">
                {{ isFirst ? "Let's go" : 'Save and continue' }}
              </UiButton>
              <UiButton v-else class="min-h-10" @click="close('completed')">Finish</UiButton>
            </div>
          </div>
        </footer>
      </div>
    </div>
  </Transition>
</template>

<style scoped>
/* Phone: fields are easy to hit, and 16 px keeps the browser from zooming in. */
@media (max-width: 639px) {
  .setup-wizard :deep(input:not([type='checkbox'])),
  .setup-wizard :deep(select) {
    height: 2.75rem;
    font-size: 1rem;
  }
}

@media (max-height: 480px) {
  /* The keyboard is open: the field matters, not the picture. */
  .wizard-stage {
    display: none;
  }

  .wizard-header {
    padding-top: 0.5rem;
    padding-bottom: 0.5rem;
  }
}

/* Phone held sideways: the picture moves to the side. */
@media (max-height: 480px) and (orientation: landscape) {
  .setup-wizard {
    flex-direction: row;
  }

  .wizard-stage {
    display: block;
    width: 13rem;
    height: 100%;
  }
}
</style>
