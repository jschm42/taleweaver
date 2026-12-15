/**
 * AI draft of the GM summary (the story text condensed for the Game Master's prompt). The result
 * goes into the draft (`editor.form.gm_summary`); the author reviews it and saves it with the
 * save bar.
 */
import { ref, type Ref } from 'vue'
import type { EditorContext } from '@/composables/editor/editorContext'
import { useToast } from '@/composables/useToast'
import { adventureService } from '@/services/adventureService'
import { fixNewlines } from '@/utils/editor_utils'

export interface GmSummaryGenerator {
  generate: () => Promise<void>
  isGenerating: Ref<boolean>
}

export function useGmSummaryGenerator(editor: EditorContext): GmSummaryGenerator {
  const toast = useToast()
  const isGenerating = ref(false)

  async function generate(): Promise<void> {
    const story = String(editor.form.original_prompt ?? '')
    if (!editor.adventureId) return
    if (!story.trim()) {
      toast.error('Add a story text first.')
      return
    }
    isGenerating.value = true
    try {
      const result = await adventureService.generateGmSummary(editor.adventureId, {
        title: String(editor.form.title ?? ''),
        original_prompt: story,
      })
      editor.form.gm_summary = fixNewlines(result.generated_text)
      toast.success('GM summary generated. Review it and save it with the save bar.')
    } catch (error: unknown) {
      toast.error(error instanceof Error ? error.message : 'Failed to generate the GM summary.')
    } finally {
      isGenerating.value = false
    }
  }

  return { generate, isGenerating }
}
