/** Tells the assistant about the open character or item form (EditEntityModal). */
import { ref, watch } from 'vue'
import { cloneValue } from '@/composables/useDraft'
import type { EditorContext } from '@/composables/editor/editorContext'
import type { EntityFormContext } from '@/composables/editor/entityFormContext'
import {
  useAssistantFormDraft,
  useAssistantPage,
  type AssistantTargetType,
} from '@/composables/editor/assistant/assistantPages'

const LABELS: Record<string, string> = { npc: 'Character', object: 'Item' }

export function useEntityAssistant(form: EntityFormContext, editor: EditorContext | null, hasOpenParts: () => boolean): void {
  // The form as it was filled; the form itself does not keep it.
  const filled = ref<Record<string, unknown> | null>(null)
  watch(
    [() => form.props.initialForm, () => form.props.show],
    () => {
      filled.value = cloneValue(form.localForm) as Record<string, unknown>
    },
    { immediate: true, flush: 'post' },
  )

  const kind = (): AssistantTargetType | null => {
    if (!form.props.show) return null
    return form.type === 'npc' || form.type === 'object' ? form.type : null
  }
  const savedId = (): string => (form.props.isCreateEntityMode ? '' : String(form.entityId))

  useAssistantPage(() => {
    const type = kind()
    if (!type) return null
    const id = savedId()
    const name = form.localForm.name || id
    return {
      page: type,
      label: id ? `${LABELS[type]}: ${name}` : `New ${LABELS[type].toLowerCase()}`,
      targetType: type,
      targetId: id || undefined,
      // The page form is only filled again when the entity is loaded into it.
      reload: form.isPage && editor ? () => editor.loadEntityFromWorld(id) : undefined,
    }
  })
  useAssistantFormDraft({
    kind,
    draft: () => form.localForm,
    saved: () => filled.value,
    atRisk: hasOpenParts,
  })
}
