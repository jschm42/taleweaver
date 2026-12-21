import { computed, ref, type ComputedRef, type Ref } from 'vue'
import type { DuelPreferences } from '@/composables/useDuelPreferences'
import { useToast } from '@/composables/useToast'
import { cardArenasService } from '@/services/cardArenasService'
import type { DuelArena } from '@/types/cardArenas'

export interface DuelArenas {
  arenas: Ref<DuelArena[]>
  /** The own arena of the next duel, null = a plain design. */
  chosen: ComputedRef<DuelArena | null>
  load: () => Promise<void>
  /** Takes over a created or changed arena and chooses it. */
  saved: (arena: DuelArena) => void
  remove: (arena: DuelArena) => Promise<void>
}

/** The player's own arenas and which one the next duel is played in. */
export function useDuelArenas(preferences: Pick<DuelPreferences, 'arenaId'>): DuelArenas {
  const toast = useToast()
  const arenas = ref<DuelArena[]>([])
  const chosen = computed(() => arenas.value.find((arena) => arena.id === preferences.arenaId.value) ?? null)

  async function load(): Promise<void> {
    try {
      arenas.value = await cardArenasService.list()
    } catch (err: unknown) {
      // The plain designs still work without the own arenas.
      toast.error(err instanceof Error ? err.message : 'Your arenas could not be loaded.')
    }
  }

  function saved(arena: DuelArena): void {
    const known = arenas.value.some((entry) => entry.id === arena.id)
    arenas.value = known
      ? arenas.value.map((entry) => (entry.id === arena.id ? arena : entry))
      : [...arenas.value, arena]
    preferences.arenaId.value = arena.id
  }

  async function remove(arena: DuelArena): Promise<void> {
    try {
      await cardArenasService.remove(arena.id)
      arenas.value = arenas.value.filter((entry) => entry.id !== arena.id)
      if (preferences.arenaId.value === arena.id) preferences.arenaId.value = ''
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : 'The arena could not be deleted.')
    }
  }

  return { arenas, chosen, load, saved, remove }
}
