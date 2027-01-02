/**
 * useRestCurtain — how long the full-screen rest animation (RestOverlay.vue) stays up.
 *
 * The turn stream sends `rest` when the time has passed; the narration is written meanwhile.
 * The curtain runs on its own timer, so a slow or failed narration never keeps it open.
 */
import { computed, onBeforeUnmount, ref, watch, type Ref } from 'vue'
import type { RestScene } from '@/components/game/rest/restSky'

/** The hours pass for so long, then the last picture stays for a moment. */
export const REST_SWEEP_MS = 6500
const REST_HOLD_MS = 1500
/** Without motion there is only one picture to look at. */
const REST_STILL_MS = 2600

export function useRestCurtain(scene: Ref<RestScene | null>, reducedMotion: Ref<boolean>) {
  const active = ref<RestScene | null>(null)
  let timer: number | null = null

  function finish(): void {
    if (timer !== null) window.clearTimeout(timer)
    timer = null
    active.value = null
  }

  watch(scene, (next) => {
    finish()
    if (!next) return
    active.value = next
    timer = window.setTimeout(finish, reducedMotion.value ? REST_STILL_MS : REST_SWEEP_MS + REST_HOLD_MS)
  })

  onBeforeUnmount(finish)

  return { active, isActive: computed(() => active.value !== null), finish }
}
