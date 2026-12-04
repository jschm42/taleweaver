import { ref } from 'vue'
import { api } from '@/composables/useApi'
import type { HeroChoices } from '@/types/heroes'

type StartWithHero = (templateId: string, heroId: string | null, redrawPortrait?: boolean) => Promise<void>

/**
 * Hero choice before a session starts (docs/specs/selectable_protagonists.md).
 *
 * `begin` loads the adventure's heroes: in "choose" mode with more than one hero it opens the
 * selection, otherwise it starts right away with the default hero. An adventure without any
 * character always opens the selection, which explains that and offers the Ghost. When the
 * heroes cannot be loaded the session start is tried anyway; its error is shown by the caller.
 */
export function useHeroSelection(start: StartWithHero) {
  const isOpen = ref(false)
  const choices = ref<HeroChoices | null>(null)
  const adventureTitle = ref('')
  const templateId = ref<string | null>(null)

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
    const mustAsk = loaded?.playable === false || (loaded?.mode === 'choose' && loaded.heroes.length > 1)
    if (!loaded || !mustAsk) {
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

  return { isOpen, choices, adventureTitle, begin, close, confirm }
}
