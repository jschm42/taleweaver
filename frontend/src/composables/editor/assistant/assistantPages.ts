/**
 * What the assistant knows about the open editor page. Pages and dialogs register themselves:
 * `useAssistantPage` says which element is open (the innermost one counts), `useAssistantDraft`
 * lends its unsaved values to the question and puts them back after a proposal was applied and
 * the editor reloaded. Outside the adventure editor both do nothing.
 */
import { computed, inject, onScopeDispose, provide, shallowRef, type ComputedRef, type InjectionKey } from 'vue'
import { cloneValue } from '@/composables/useDraft'
import { changedValues, type FieldValues } from '@/composables/editor/assistant/assistantDrafts'

export type AssistantTargetType =
  | 'scene'
  | 'object'
  | 'npc'
  | 'exit'
  | 'protagonist'
  | 'sequence'
  | 'quest'
  | 'section'
  | 'cutscene'
  | 'script'
  | 'adventure'

export interface AssistantPage {
  /** Key of the page type, e.g. `npc` or `time`. */
  page: string
  /** Shown above the conversation, e.g. "Character: Mira". */
  label: string
  targetType?: AssistantTargetType
  targetId?: string
  /** Fills the page's form again after the editor reloaded. */
  reload?: () => void
}

export interface AssistantDraft {
  /** The element type the values belong to. */
  kind: () => AssistantTargetType | null
  /** Unsaved values by field name. */
  unsaved: () => FieldValues
  /** Puts unsaved values back after a reload. */
  restore: (values: FieldValues) => void
  /** Takes over fields a proposal changed; only for drafts that a reload leaves alone. */
  takeOver?: (fields: string[]) => void
  /** True while the draft holds input that a reload would drop for good. */
  atRisk?: () => boolean
}

export interface AssistantPages {
  current: ComputedRef<AssistantPage>
  drafts: () => AssistantDraft[]
  /** Unsaved values of the element that is open. */
  unsaved: () => FieldValues
  /** For the providing component itself, which cannot inject; others use `useAssistantDraft`. */
  addDraft: (draft: AssistantDraft) => () => void
}

interface Registry {
  addPage: (read: () => AssistantPage | null) => () => void
  addDraft: (draft: AssistantDraft) => () => void
}

const REGISTRY: InjectionKey<Registry> = Symbol('assistant-pages')

/** Called once by the editor view; `fallback` describes the page when nothing registered. */
export function provideAssistantPages(fallback: () => AssistantPage): AssistantPages {
  const pages = shallowRef<(() => AssistantPage | null)[]>([])
  const drafts = shallowRef<AssistantDraft[]>([])

  const registry: Registry = {
    addPage(read) {
      pages.value = [...pages.value, read]
      return () => {
        pages.value = pages.value.filter((entry) => entry !== read)
      }
    },
    addDraft(draft) {
      drafts.value = [...drafts.value, draft]
      return () => {
        drafts.value = drafts.value.filter((entry) => entry !== draft)
      }
    },
  }
  provide(REGISTRY, registry)

  const current = computed(() => {
    for (const read of [...pages.value].reverse()) {
      const page = read()
      if (page) return page
    }
    return fallback()
  })

  function unsaved(): FieldValues {
    const own = drafts.value.filter((draft) => draft.kind() === current.value.targetType)
    return Object.assign({}, ...own.map((draft) => draft.unsaved())) as FieldValues
  }

  return { current, drafts: () => drafts.value, unsaved, addDraft: registry.addDraft }
}

export function useAssistantPage(read: () => AssistantPage | null): void {
  const registry = inject(REGISTRY, null)
  if (registry) onScopeDispose(registry.addPage(read))
}

export function useAssistantDraft(draft: AssistantDraft): void {
  const registry = inject(REGISTRY, null)
  if (registry) onScopeDispose(registry.addDraft(draft))
}

export interface FormDraftOptions {
  kind: () => AssistantTargetType | null
  /** The object the form writes to; null while the form is closed. */
  draft: () => object | null | undefined
  /** The stored values in the same shape. */
  saved: () => object | null | undefined
  /** The form keeps its values when the editor reloads (useDraft, dialogs). */
  survivesReload?: boolean
  atRisk?: () => boolean
}

/** Registers an ordinary form: an object of fields next to its stored state. */
export function useAssistantFormDraft(options: FormDraftOptions): void {
  const fields = (source: () => object | null | undefined): FieldValues | null => (source() as FieldValues) ?? null

  function takeOver(changed: string[]): void {
    const draft = fields(options.draft)
    const saved = fields(options.saved)
    if (!draft || !saved) return
    for (const field of changed) {
      if (field in saved) draft[field] = cloneValue(saved[field])
    }
  }

  useAssistantDraft({
    kind: options.kind,
    unsaved: () => changedValues(fields(options.draft), fields(options.saved)),
    restore: (values) => {
      const draft = fields(options.draft)
      if (draft) Object.assign(draft, values)
    },
    takeOver: options.survivesReload ? takeOver : undefined,
    atRisk: options.atRisk,
  })
}
