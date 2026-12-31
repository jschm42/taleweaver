/** State of the assistant column: the conversation of one adventure, sending and applying. */
import { computed, nextTick, onScopeDispose, ref, toRaw, watch, type Ref } from 'vue'
import type { FixProposal } from '@/services/adventureService'
import { assistantService, type AssistantPagePayload, type ContextLevel } from '@/services/assistantService'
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
  /** `<message id>:<position>` of the proposal being applied. */
  const applying = ref<string | null>(null)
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

  async function ask(text: string, signal: AbortSignal): Promise<void> {
    const history = historyMessages(conversation.value)
    add({ role: 'user', text })
    const reply = await assistantService.ask(
      adventureId.value,
      {
        message: text,
        history: historyEntries(history),
        history_summary: conversation.value.summary,
        page: pagePayload(),
        context_level: level.value,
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

  async function send(text = input.value.trim()): Promise<void> {
    if (!text || sending.value) return
    input.value = ''
    sending.value = true
    const controller = new AbortController()
    request = controller
    try {
      await ask(text, controller.signal)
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
    void send(question.text)
  }

  function clear(): void {
    stop()
    conversation.value = emptyConversation()
    store()
  }

  async function mayReload(): Promise<boolean> {
    if (!pages.drafts().some((draft) => draft.atRisk?.())) return true
    return confirm({
      title: 'Apply without saving first?',
      message: 'This page has unsaved combat or companion settings. Applying the proposal reloads the page and can discard them.',
      confirmLabel: 'Apply anyway',
      cancelLabel: 'Save first',
      danger: true,
    })
  }

  /** Reloads the editor and puts back what the author typed but did not save. */
  async function reloadKeepingInput(proposal: FixProposal): Promise<void> {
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

  async function apply(message: AssistantMessage, index: number): Promise<void> {
    const proposal = message.proposals?.[index]
    if (!proposal || applying.value || !(await mayReload())) return
    applying.value = `${message.id}:${index}`
    try {
      const result = await assistantService.apply(adventureId.value, proposal)
      if (result.status === 'no_op') {
        toast.error(result.message || 'No changes were applied.')
        return
      }
      message.applied = [...(message.applied ?? []), index]
      store()
      await reloadKeepingInput(proposal)
      if (result.status === 'partial') toast.info(result.message || 'Only a part of the proposal was applied.')
      else toast.success(`Applied: ${proposal.title}`)
    } catch (error) {
      toast.error(errorText(error, 'The proposal could not be applied.'))
    } finally {
      applying.value = null
    }
  }

  return { messages, input, level, conversationTokens, pagePayload, sending, applying, canSend, send, stop, retry, clear, apply }
}

export type AssistantChat = ReturnType<typeof useAssistantChat>
