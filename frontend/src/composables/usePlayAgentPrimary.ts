import { computed } from 'vue'
import { Pause, Play, StepForward } from 'lucide-vue-next'
import { usePlayAgent } from '@/composables/usePlayAgent'

/** The Play-Agent's main button: Next step in Step mode, otherwise Pause / Resume. */
export function usePlayAgentPrimary() {
  const { agentPaused, isStepMode, canRunStep, nextStep, togglePause } = usePlayAgent()

  const primaryLabel = computed(() => {
    if (isStepMode.value) return 'Next step'
    return agentPaused.value ? 'Resume' : 'Pause'
  })

  const primaryIcon = computed(() => {
    if (isStepMode.value) return StepForward
    return agentPaused.value ? Play : Pause
  })

  const primaryDisabled = computed(() => isStepMode.value && !canRunStep.value)

  function runPrimary(): void {
    if (isStepMode.value) {
      void nextStep()
      return
    }
    togglePause()
  }

  return { primaryLabel, primaryIcon, primaryDisabled, runPrimary }
}
