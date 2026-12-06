import { ref } from 'vue'
import { api } from '@/composables/useApi'
import { characterLibraryService } from '@/services/characterLibraryService'
import { notificationService } from '@/services/notificationService'
import type { HeroChoices, HeroPreset } from '@/types/heroes'

type StartWithHero = (templateId: string, heroId: string | null, redrawPortrait?: boolean) => Promise<void>

/** Older servers send no `ask`: choose mode with several heroes, or an unplayable adventure. */
function mustAsk(choices: HeroChoices): boolean {
  if (typeof choices.ask === 'boolean') return choices.ask
  return choices.playable === false || (choices.mode === 'choose' && choices.heroes.length > 1)
}

/**
 * Hero choice before a session starts (docs/specs/selectable_protagonists.md).
 *
 * `begin` loads the adventure's heroes and opens the selection when the server asks for it
 * (several prepared heroes in "choose" mode, own characters allowed, or no playable character);
 * otherwise it starts right away with the preselected hero. When the heroes cannot be loaded
 * the session start is tried anyway; its error is shown by the caller. `confirmNew` stores a
 * character the player created on the selection screen in their library and starts with it.
 */
export function useHeroSelection(start: StartWithHero) {
  const isOpen = ref(false)
  const choices = ref<HeroChoices | null>(null)
  const adventureTitle = ref('')
  const templateId = ref<string | null>(null)
  const isSavingNew = ref(false)

  async function loadChoices(id: string): Promise<HeroChoices | null> {
    try {
      return await api.getHeroes(id)
    } catch (error) {
      console.warn('Heroes could not be loaded; starting with the default hero.', error)
      return null
    }
  }

  async function begin(id: string, title: string): Promise<void> {
    const loaded = await loadChoices(id)
    if (!loaded || !mustAsk(loaded)) {
      await start(id, null)
      return
    }
    templateId.value = id
    adventureTitle.value = title
    choices.value = loaded
    isOpen.value = true
  }

  function close(): void {
    isOpen.value = false
    templateId.value = null
  }

  /** `redrawPortrait`: a library hero's portrait is redrawn in the adventure's style. */
  async function confirm(heroId: string, redrawPortrait = false): Promise<void> {
    const id = templateId.value
    if (!id) return
    await start(id, heroId, redrawPortrait)
    close()
  }

  /** Saves the new character to "My characters", then starts with it. */
  async function confirmNew(sheet: Partial<HeroPreset>, redrawPortrait = false): Promise<void> {
    if (!templateId.value || isSavingNew.value) return
    isSavingNew.value = true
    try {
      const created = await characterLibraryService.create(sheet)
      await confirm(`library:${created.id}`, redrawPortrait)
    } catch (error: unknown) {
      notificationService.error(error instanceof Error && error.message ? error.message : 'The character could not be saved.')
    } finally {
      isSavingNew.value = false
    }
  }

  return { isOpen, choices, adventureTitle, templateId, isSavingNew, begin, close, confirm, confirmNew }
}
