/** State of the "My characters" pages: the library list, the style catalog and imports. */
import { computed, ref, type ComputedRef, type Ref } from 'vue'
import type { DefaultCharacter, LibraryCharacter } from '@/types/heroes'
import { api } from '@/composables/useApi'
import { characterLibraryService } from '@/services/characterLibraryService'
import { useToast } from '@/composables/useToast'

/** Mirrors MAX_LIBRARY_CHARACTERS in backend/engine/characters/library.py. */
export const LIBRARY_LIMIT = 50

export interface CharacterLibraryState {
  characters: Ref<LibraryCharacter[]>
  defaults: Ref<DefaultCharacter[]>
  loading: Ref<boolean>
  importing: Ref<boolean>
  importingDefault: Ref<string>
  styleOptions: Ref<string[]>
  knownTags: ComputedRef<string[]>
  load: () => Promise<void>
  /** Puts a new or changed character first (the list is sorted by last change). */
  upsert: (character: LibraryCharacter) => void
  drop: (id: string) => void
  create: (name: string) => Promise<LibraryCharacter | null>
  importFile: (file: File) => Promise<LibraryCharacter | null>
  importDefault: (entry: DefaultCharacter) => Promise<LibraryCharacter | null>
}

function errorText(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback
}

export function useCharacterLibrary(): CharacterLibraryState {
  const toast = useToast()
  const characters = ref<LibraryCharacter[]>([])
  const defaults = ref<DefaultCharacter[]>([])
  const loading = ref(true)
  const importing = ref(false)
  const importingDefault = ref('')
  const styleOptions = ref<string[]>([])

  const knownTags = computed(() => [...new Set(characters.value.flatMap((c) => c.sheet.tags))].sort())

  async function loadStyles(): Promise<void> {
    try {
      const settings = await api.getSettings({ includeAvailableConstants: false })
      styleOptions.value = (settings.image_styles_catalog || [])
        .map((style) => String(style.name || style.id || ''))
        .filter(Boolean)
    } catch {
      // The style field still takes free text without the catalog.
      styleOptions.value = []
    }
  }

  async function load(): Promise<void> {
    loading.value = true
    try {
      const [list, defaultList] = await Promise.all([
        characterLibraryService.list(),
        characterLibraryService.listDefaults().catch(() => [] as DefaultCharacter[]),
        loadStyles(),
      ])
      characters.value = list
      defaults.value = defaultList
    } catch (error: unknown) {
      toast.error(errorText(error, 'Failed to load your characters.'))
    } finally {
      loading.value = false
    }
  }

  function upsert(character: LibraryCharacter): void {
    characters.value = [character, ...characters.value.filter((c) => c.id !== character.id)]
  }

  function drop(id: string): void {
    characters.value = characters.value.filter((c) => c.id !== id)
  }

  async function create(name: string): Promise<LibraryCharacter | null> {
    try {
      const character = await characterLibraryService.create({ name })
      upsert(character)
      return character
    } catch (error: unknown) {
      toast.error(errorText(error, 'Failed to create the character.'))
      return null
    }
  }

  async function importFile(file: File): Promise<LibraryCharacter | null> {
    importing.value = true
    try {
      const { warnings, ...character } = await characterLibraryService.importBundle(file)
      upsert(character)
      toast.success(`${character.sheet.name} imported.`)
      warnings.forEach((warning) => toast.warn(warning))
      return character
    } catch (error: unknown) {
      toast.error(errorText(error, 'Failed to import the character.'))
      return null
    } finally {
      importing.value = false
    }
  }

  async function importDefault(entry: DefaultCharacter): Promise<LibraryCharacter | null> {
    importingDefault.value = entry.key
    try {
      const character = await characterLibraryService.importDefault(entry.key)
      upsert(character)
      toast.success(`Added "${entry.name}" to your characters.`)
      return character
    } catch (error: unknown) {
      toast.error(errorText(error, 'The character could not be added.'))
      return null
    } finally {
      importingDefault.value = ''
    }
  }

  return {
    characters,
    defaults,
    loading,
    importing,
    importingDefault,
    styleOptions,
    knownTags,
    load,
    upsert,
    drop,
    create,
    importFile,
    importDefault,
  }
}
