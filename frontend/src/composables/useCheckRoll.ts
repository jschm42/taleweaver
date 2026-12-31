import { ref, type Ref } from 'vue'
import type { CheckResult } from '@/types'

/** Longest wait for the animation, e.g. when the panel that shows it is gone. */
const MAX_WAIT_MS = 6000

/** Shows a rolled check and waits until the player has seen it. */
export function useCheckRoll(): {
  roll: Ref<CheckResult | null>
  showRoll: (check: CheckResult) => Promise<void>
  finishRoll: () => void
} {
  const roll = ref<CheckResult | null>(null)
  let resolveShown: (() => void) | null = null

  const finishRoll = (): void => {
    resolveShown?.()
    resolveShown = null
  }

  const showRoll = (check: CheckResult): Promise<void> => {
    roll.value = check
    return new Promise(resolve => {
      resolveShown = resolve
      window.setTimeout(resolve, MAX_WAIT_MS)
    })
  }

  return { roll, showRoll, finishRoll }
}
