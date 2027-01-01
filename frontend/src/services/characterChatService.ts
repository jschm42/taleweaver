import { apiFetch } from '@/services/http'
import type {
  CharacterChat,
  CharacterChatDetailResponse,
  CharacterChatMessage,
  ChatStreamHandlers,
  CreateCharacterChatRequest,
  UpdateCharacterChatRequest,
} from '@/types/characterChat'

const BASE = '/character-chats'
const STREAM_TIMEOUT_MS = 180000

async function parseError(res: Response): Promise<Error> {
  const text = await res.text()
  try {
    const body = JSON.parse(text) as { detail?: unknown }
    if (typeof body.detail === 'string') return new Error(body.detail)
    if (
      body.detail &&
      typeof body.detail === 'object' &&
      typeof (body.detail as { message?: unknown }).message === 'string'
    ) {
      return new Error((body.detail as { message: string }).message)
    }
  } catch {
    // Fallback to raw text
  }
  return new Error(text.trim() || `Request failed (${res.status}).`)
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const includeJson = typeof init.body === 'string'
  const res = await apiFetch(`${BASE}${path}`, { ...init, includeJson })
  if (!res.ok) throw await parseError(res)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

export interface ParsedSseEvent {
  event: string
  data: string
}

/** Parse complete SSE frames from a text buffer, returning events and the trailing remainder. */
export function extractSseFrames(buffer: string): { frames: ParsedSseEvent[]; rest: string } {
  const normalized = buffer.replace(/\r\n/g, '\n')
  const parts = normalized.split('\n\n')
  const rest = parts.pop() ?? ''
  const frames: ParsedSseEvent[] = []
  for (const part of parts) {
    if (!part.trim()) continue
    let event = 'message'
    const dataLines: string[] = []
    for (const line of part.split('\n')) {
      if (line.startsWith('event:')) {
        event = line.slice(6).trim()
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim())
      }
    }
    if (dataLines.length > 0) {
      frames.push({ event, data: dataLines.join('\n') })
    }
  }
  return { frames, rest }
}

function dispatchSseFrame(frame: ParsedSseEvent, handlers: ChatStreamHandlers): void {
  let payload: Record<string, unknown>
  try {
    payload = JSON.parse(frame.data) as Record<string, unknown>
  } catch {
    return
  }
  if (frame.event === 'user_message' && payload.message) {
    handlers.onUserMessage?.(payload.message as CharacterChatMessage)
  } else if (frame.event === 'reply_start') {
    handlers.onReplyStart?.(
      payload as { turn_index: number; speaker_id: string; speaker_name: string },
    )
  } else if (frame.event === 'reply_delta') {
    handlers.onReplyDelta?.(payload as { turn_index: number; delta: string })
  } else if (frame.event === 'reply_end') {
    handlers.onReplyEnd?.(payload as { turn_index: number })
  } else if (frame.event === 'done') {
    handlers.onDone?.((payload.messages as CharacterChatMessage[]) ?? [])
  } else if (frame.event === 'error') {
    handlers.onError?.(String(payload.detail || 'Reply generation failed.'))
  }
}

async function consumeStream(
  path: string,
  body: Record<string, unknown> | null,
  handlers: ChatStreamHandlers,
): Promise<void> {
  const res = await apiFetch(`${BASE}${path}`, {
    method: 'POST',
    includeJson: body !== null,
    body: body !== null ? JSON.stringify(body) : undefined,
    headers: { Accept: 'text/event-stream' },
    timeoutMs: STREAM_TIMEOUT_MS,
  })
  if (!res.ok) throw await parseError(res)
  if (!res.body) throw new Error('Empty response stream.')

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const { frames, rest } = extractSseFrames(buffer)
    buffer = rest
    for (const frame of frames) {
      dispatchSseFrame(frame, handlers)
    }
  }
  if (buffer.trim()) {
    const { frames } = extractSseFrames(`${buffer}\n\n`)
    for (const frame of frames) {
      dispatchSseFrame(frame, handlers)
    }
  }
}

export const characterChatService = {
  list(): Promise<CharacterChat[]> {
    return call('')
  },
  get(chatId: string, options: { limit?: number; before?: string } = {}): Promise<CharacterChatDetailResponse> {
    const params = new URLSearchParams()
    if (options.limit) params.set('limit', String(options.limit))
    if (options.before) params.set('before', options.before)
    const qs = params.toString()
    return call(`/${encodeURIComponent(chatId)}${qs ? `?${qs}` : ''}`)
  },
  create(payload: CreateCharacterChatRequest): Promise<CharacterChat> {
    return call('', { method: 'POST', body: JSON.stringify(payload) })
  },
  update(chatId: string, payload: UpdateCharacterChatRequest): Promise<CharacterChat> {
    return call(`/${encodeURIComponent(chatId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    })
  },
  remove(chatId: string): Promise<void> {
    return call(`/${encodeURIComponent(chatId)}`, { method: 'DELETE' })
  },
  sendMessage(
    chatId: string,
    payload: { content?: string; continue_group?: boolean },
    handlers: ChatStreamHandlers,
  ): Promise<void> {
    return consumeStream(`/${encodeURIComponent(chatId)}/messages`, payload, handlers)
  },
  retry(chatId: string, handlers: ChatStreamHandlers): Promise<void> {
    return consumeStream(`/${encodeURIComponent(chatId)}/retry`, null, handlers)
  },
  async exportMarkdown(chatId: string, fallbackTitle: string): Promise<void> {
    const res = await apiFetch(`${BASE}/${encodeURIComponent(chatId)}/export`, { method: 'GET' })
    if (!res.ok) throw await parseError(res)
    const blob = await res.blob()
    const header = res.headers.get('Content-Disposition') || ''
    const match = /filename="?([^";]+)"?/i.exec(header)
    const filename = match?.[1] || `${fallbackTitle || 'character-chat'}.md`
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
  },
}
