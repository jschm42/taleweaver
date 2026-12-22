import { computed, ref, type ComputedRef, type Ref } from 'vue'
import type { DuelPreferences } from '@/composables/useDuelPreferences'
import { useToast } from '@/composables/useToast'
import { cardArenasService } from '@/services/cardArenasService'
import type { DefaultArena, DuelArena } from '@/types/cardArenas'

export interface DuelArenas {
  arenas: Ref<DuelArena[]>
  defaults: Ref<DefaultArena[]>
  importingDefault: Ref<string>
  /** The own arena of the next duel, null = a plain design. */
  chosen: ComputedRef<DuelArena | null>
  load: () => Promise<void>
  /** Takes over a created or changed arena and chooses it. */
  saved: (arena: DuelArena) => void
  remove: (arena: DuelArena) => Promise<void>
  importDefault: (arena: DefaultArena) => Promise<DuelArena | null>
}

/** The player's own arenas and which one the next duel is played in. */
export function useDuelArenas(preferences: Pick<DuelPreferences, 'arenaId'>): DuelArenas {
  const toast = useToast()
  const arenas = ref<DuelArena[]>([])
  const defaults = ref<DefaultArena[]>([])
  const importingDefault = ref('')
  const chosen = computed(() => arenas.value.find((arena) => arena.id === preferences.arenaId.value) ?? null)

  async function load(): Promise<void> {
    try {
      const [own, shipped] = await Promise.all([
        cardArenasService.list(),
        cardArenasService.listDefaults().catch(() => [] as DefaultArena[]),
      ])
      arenas.value = own
      defaults.value = shipped
    } catch (err: unknown) {
      // The plain designs still work without the own arenas.
      toast.error(err instanceof Error ? err.message : 'Your arenas could not be loaded.')
    }
  }

  async function importDefault(arena: DefaultArena): Promise<DuelArena | null> {
    importingDefault.value = arena.key
    try {
      const created = await cardArenasService.importDefault(arena.key)
      saved(created)
      toast.success(`Added "${arena.name}" to your arenas.`)
      return created
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : 'The arena could not be added.')
      return null
    } finally {
      importingDefault.value = ''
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

  return { arenas, defaults, importingDefault, chosen, load, saved, remove, importDefault }
}
