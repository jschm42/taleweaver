/** State of the assistant column: the conversation of one adventure, sending and applying. */
import { computed, nextTick, onScopeDispose, ref, toRaw, watch, type Ref } from 'vue'
import type { ValidationFinding } from '@/services/adventureService'
import { assistantService, type AssistantPagePayload, type AssistantProposal, type ContextLevel } from '@/services/assistantService'
import { useToast } from '@/composables/useToast'
import { useConfirm } from '@/composables/useDialogs'
import type { AssistantPages } from '@/composables/editor/assistant/assistantPages'
import { patchedFields, valuesToSend, withoutFields } from '@/composables/editor/assistant/assistantDrafts'
import {
  applySummary,
  emptyConversation,
  historyEntries,
  historyMessages,
  historyTokens,
  loadConversation,
  storeConversation,
  type AssistantMessage,
  type Conversation,
} from '@/composables/editor/assistant/assistantConversation'

let nextId = 0
const messageId = (): string => `${Date.now()}-${(nextId += 1)}`
const findingTexts = (findings: ValidationFinding[]): string[] => findings.map((finding) => finding.message)
const errorText = (error: unknown, fallback: string): string => (error instanceof Error && error.message) || fallback

export function useAssistantChat(
  adventureId: Ref<string>,
  pages: AssistantPages,
  refresh: () => Promise<unknown>,
) {
  const toast = useToast()
  const confirm = useConfirm()
  const conversation = ref<Conversation>(loadConversation(adventureId.value))
  const input = ref('')
  const sending = ref(false)
  /** Starts small every time the editor opens, so the large context is never left on by accident. */
  const level = ref<ContextLevel>('page')
  /** `<message id>:<position>` of the proposal being applied or undone. */
  const busy = ref<string | null>(null)
  let request: AbortController | null = null

  const messages = computed(() => conversation.value.messages)
  const conversationTokens = computed(() => historyTokens(conversation.value))
  const canSend = computed(() => input.value.trim().length > 0 && !sending.value)

  watch(adventureId, (id) => {
    request?.abort()
    conversation.value = loadConversation(id)
  })
  onScopeDispose(() => request?.abort())

  const store = (): void => storeConversation(adventureId.value, toRaw(conversation.value))

  function add(message: Omit<AssistantMessage, 'id'>): void {
    conversation.value.messages.push({ id: messageId(), ...message })
    store()
  }

  function pagePayload(): AssistantPagePayload {
    const page = pages.current.value
    return {
      page: page.page,
      label: page.label.slice(0, 200),
      target_type: page.targetType,
      target_id: page.targetId,
      values: valuesToSend(pages.unsaved()),
    }
  }

  async function ask(text: string, suggested: boolean, signal: AbortSignal): Promise<void> {
    const history = historyMessages(conversation.value)
    add({ role: 'user', text, suggested })
    const reply = await assistantService.ask(
      adventureId.value,
      {
        message: text,
        history: historyEntries(history),
        history_summary: conversation.value.summary,
        page: pagePayload(),
        context_level: level.value,
        suggested,
      },
      signal,
    )
    if (signal.aborted) return
    applySummary(conversation.value, history, reply.history_summary, reply.summarized_messages)
    if (reply.answer || reply.proposals.length > 0) {
      add({ role: 'assistant', text: reply.answer, proposals: reply.proposals })
    }
    if (reply.error) add({ role: 'assistant', text: reply.error, failed: true })
  }

  async function sendText(text: string, suggested: boolean): Promise<void> {
    if (!text || sending.value) return
    sending.value = true
    const controller = new AbortController()
    request = controller
    try {
      await ask(text, suggested, controller.signal)
    } catch (error) {
      if (!controller.signal.aborted) {
        add({ role: 'assistant', text: errorText(error, 'The assistant could not answer.'), failed: true })
      }
    } finally {
      if (request === controller) {
        sending.value = false
        request = null
      }
    }
  }

  async function send(): Promise<void> {
    if (!canSend.value) return
    const text = input.value.trim()
    input.value = ''
    await sendText(text, false)
  }

  /** Sends one of the editor's suggestions; what is typed stays in the input. */
  const sendSuggestion = (text: string): Promise<void> => sendText(text, true)

  /** Stops waiting and gives the question back for editing. */
  function stop(): void {
    if (!request) return
    request.abort()
    request = null
    sending.value = false
    const last = conversation.value.messages.at(-1)
    if (last?.role !== 'user') return
    conversation.value.messages.pop()
    if (!input.value) input.value = last.text
    store()
  }

  /** Sends the question before a failed answer again. */
  function retry(message: AssistantMessage): void {
    const list = conversation.value.messages
    const index = list.findIndex((entry) => entry.id === message.id)
    const question = list[index - 1]
    if (sending.value || question?.role !== 'user') return
    list.splice(index - 1, 2)
    void sendText(question.text, question.suggested ?? false)
  }

  function clear(): void {
    stop()
    conversation.value = emptyConversation()
    store()
  }

  async function mayReload(): Promise<boolean> {
    if (!pages.drafts().some((draft) => draft.atRisk?.())) return true
    return confirm({
      title: 'Continue without saving first?',
      message: 'This page has unsaved combat or companion settings. The change reloads the page and can discard them.',
      confirmLabel: 'Continue',
      cancelLabel: 'Save first',
      danger: true,
    })
  }

  /** Reloads the editor and puts back what the author typed but did not save. */
  async function reloadKeepingInput(proposal: AssistantProposal): Promise<void> {
    const page = pages.current.value
    const kept = pages.drafts().map((draft) => ({
      draft,
      values: draft.unsaved(),
      fields: patchedFields(proposal.patches, draft.kind() ?? undefined, draft.kind() === page.targetType ? page.targetId : undefined),
    }))
    await refresh()
    await nextTick()
    page.reload?.()
    await nextTick()
    for (const { draft, values, fields } of kept) {
      draft.takeOver?.(fields)
      draft.restore(withoutFields(values, fields))
    }
  }

  function confirmDeletion(proposal: AssistantProposal): Promise<boolean> {
    return confirm({
      title: `${proposal.title}?`,
      message: 'The element is deleted from the adventure. You can undo this in the assistant until the same place is changed again.',
      confirmLabel: 'Delete',
      danger: true,
    })
  }

  async function runOn(message: AssistantMessage, index: number, action: () => Promise<void>, failure: string): Promise<void> {
    if (busy.value || !(await mayReload())) return
    busy.value = `${message.id}:${index}`
    try {
      await action()
    } catch (error) {
      toast.error(errorText(error, failure))
    } finally {
      busy.value = null
    }
  }

  /** Applies the selected part of a proposal; the card then shows exactly that part. */
  async function apply(message: AssistantMessage, index: number, proposal: AssistantProposal): Promise<void> {
    const deletes = proposal.patches.some((patch) => patch.target_type.startsWith('delete_'))
    if (deletes && !(await confirmDeletion(proposal))) return
    await runOn(message, index, async () => {
      const result = await assistantService.apply(adventureId.value, proposal)
      if (result.status === 'no_op') {
        toast.error(result.message || 'No changes were applied.')
        return
      }
      message.proposals?.splice(index, 1, proposal)
      message.changes = {
        ...message.changes,
        [index]: { id: result.change_id ?? null, findings: findingTexts(result.new_findings) },
      }
      store()
      await reloadKeepingInput(proposal)
      if (result.status === 'partial') toast.info(result.message || 'Only a part of the proposal was applied.')
    }, 'The proposal could not be applied.')
  }

  async function undo(message: AssistantMessage, index: number): Promise<void> {
    const proposal = message.proposals?.[index]
    const changeId = message.changes?.[index]?.id
    if (!proposal || !changeId) return
    await runOn(message, index, async () => {
      await assistantService.undo(adventureId.value, changeId)
      const { [index]: _undone, ...others } = message.changes ?? {}
      message.changes = others
      store()
      await reloadKeepingInput(proposal)
    }, 'The change could not be undone.')
  }

  return { messages, input, level, conversationTokens, pagePayload, sending, busy, canSend, send, sendSuggestion, stop, retry, clear, apply, undo }
}

export type AssistantChat = ReturnType<typeof useAssistantChat>
