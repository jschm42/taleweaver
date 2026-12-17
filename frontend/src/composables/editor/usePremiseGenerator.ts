/**
 * AI draft of the premise (the Game Master's setting frame) from the plot and the chapter
 * titles; the story text is never used (docs/specs/gm_context.md). The result goes into the
 * draft (`editor.form.premise`); the author reviews it and saves it with the save bar.
 */
import { ref, type Ref } from 'vue'
import type { EditorContext } from '@/composables/editor/editorContext'
import { useToast } from '@/composables/useToast'
import { adventureService } from '@/services/adventureService'
import { fixNewlines } from '@/utils/editor_utils'

export interface PremiseGenerator {
  generate: () => Promise<void>
  isGenerating: Ref<boolean>
}

export function usePremiseGenerator(editor: EditorContext): PremiseGenerator {
  const toast = useToast()
  const isGenerating = ref(false)

  async function generate(): Promise<void> {
    const plot = String(editor.form.plot ?? '')
    if (!editor.adventureId) return
    if (!plot.trim()) {
      toast.error('Add a plot first.')
      return
    }
    isGenerating.value = true
    try {
      const result = await adventureService.generatePremise(editor.adventureId, {
        title: String(editor.form.title ?? ''),
        plot,
      })
      editor.form.premise = fixNewlines(result.generated_text)
      toast.success('Premise drafted. Check that it gives away no twist, then save it.')
    } catch (error: unknown) {
      toast.error(error instanceof Error ? error.message : 'Failed to generate the premise.')
    } finally {
      isGenerating.value = false
    }
  }

  return { generate, isGenerating }
}
