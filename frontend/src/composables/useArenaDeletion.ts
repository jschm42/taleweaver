import { useConfirm } from '@/composables/useDialogs'
import type { DuelArenas } from '@/composables/useDuelArenas'
import type { DuelArena } from '@/types/cardArenas'

/** Deletes an own arena after asking. */
export function useArenaDeletion(state: Pick<DuelArenas, 'remove'>): (arena: DuelArena) => Promise<void> {
  const confirm = useConfirm()
  return async (arena) => {
    const agreed = await confirm({
      title: `Delete the arena "${arena.name}"?`,
      message: 'Its background image is deleted. Running duels in it go on in a plain design. Your music stays.',
      confirmLabel: 'Delete arena',
      danger: true,
    })
    if (agreed) await state.remove(arena)
  }
}
