/**
 * The player's character library (`/api/characters`, docs/specs/selectable_protagonists.md,
 * section 6): heroes kept outside any adventure, their portraits and `.twe` files.
 */
import { apiFetch } from '@/services/http'
import type {
  CharacterFieldRequest,
  CharacterGenerateRequest,
  CharacterGenerator,
  CharacterIdeaRequest,
  DefaultCharacter,
  GeneratedCharacter,
  HeroPreset,
  LibraryCharacter,
  LibraryCharacterImport,
  PortraitRequest,
} from '@/types/heroes'

const BASE = '/characters'
// Drawing a portrait waits for the image provider.
const PORTRAIT_TIMEOUT_MS = 180000
// AI character sheets wait for the language model.
export const GENERATE_TIMEOUT_MS = 120000

async function failure(res: Response): Promise<Error> {
  const text = await res.text()
  try {
    const body = JSON.parse(text) as { detail?: unknown }
    if (typeof body.detail === 'string') return new Error(body.detail)
  } catch {
    // Not JSON: fall back to the status line below.
  }
  return new Error(text.trim() || `Request failed (${res.status}).`)
}

async function call<T>(path: string, init: RequestInit & { timeoutMs?: number } = {}): Promise<T> {
  const json = typeof init.body === 'string'
  const res = await apiFetch(`${BASE}${path}`, { ...init, includeJson: json })
  if (!res.ok) throw await failure(res)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

function fileBody(file: File): FormData {
  const form = new FormData()
  form.append('file', file)
  return form
}

/** The download name from Content-Disposition, else `character.twe`. */
function downloadName(res: Response): string {
  const header = res.headers.get('Content-Disposition') || ''
  const match = /filename="?([^";]+)"?/i.exec(header)
  return match?.[1] || 'character.twe'
}

export const characterLibraryService = {
  generate(request: CharacterGenerateRequest): Promise<GeneratedCharacter> {
    return call('/generate/sheet', { method: 'POST', body: JSON.stringify(request), timeoutMs: GENERATE_TIMEOUT_MS })
  },
  generateField({ field, prompt, sheet }: CharacterFieldRequest): Promise<GeneratedCharacter> {
    return call('/generate/field', { method: 'POST', body: JSON.stringify({ field, prompt, sheet }), timeoutMs: GENERATE_TIMEOUT_MS })
  },
  async suggestIdea(request: CharacterIdeaRequest): Promise<string> {
    const res = await call<{ text: string }>('/generate/idea', {
      method: 'POST',
      body: JSON.stringify(request),
      timeoutMs: GENERATE_TIMEOUT_MS,
    })
    return res.text
  },
  list(): Promise<LibraryCharacter[]> {
    return call('')
  },
  async listDefaults(): Promise<DefaultCharacter[]> {
    const res = await call<{ characters: DefaultCharacter[] }>('/defaults')
    return res.characters
  },
  importDefault(key: string): Promise<LibraryCharacter> {
    return call(`/defaults/${encodeURIComponent(key)}`, { method: 'POST' })
  },
  get(id: string): Promise<LibraryCharacter> {
    return call(`/${encodeURIComponent(id)}`)
  },
  create(sheet: Partial<HeroPreset>): Promise<LibraryCharacter> {
    return call('', { method: 'POST', body: JSON.stringify({ sheet }) })
  },
  update(id: string, sheet: HeroPreset): Promise<LibraryCharacter> {
    return call(`/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify({ sheet }) })
  },
  remove(id: string): Promise<void> {
    return call(`/${encodeURIComponent(id)}`, { method: 'DELETE' })
  },
  duplicate(id: string): Promise<LibraryCharacter> {
    return call(`/${encodeURIComponent(id)}/duplicate`, { method: 'POST' })
  },
  /** Copies an NPC of an own adventure; `warnings` name what was left out. */
  copyFromNpc(templateId: string, npcId: string): Promise<LibraryCharacterImport> {
    return call('/from-npc', { method: 'POST', body: JSON.stringify({ template_id: templateId, npc_id: npcId }) })
  },
  importBundle(file: File): Promise<LibraryCharacterImport> {
    return call('/import', { method: 'POST', body: fileBody(file) })
  },
  /** An image prompt from the stored sheet, or `prompt` improved; nothing is stored. */
  async suggestPortraitPrompt(id: string, prompt: string): Promise<string> {
    const res = await call<{ prompt: string }>(`/${encodeURIComponent(id)}/portrait/suggest-prompt`, {
      method: 'POST',
      body: JSON.stringify({ prompt }),
      timeoutMs: GENERATE_TIMEOUT_MS,
    })
    return res.prompt
  },
  drawPortrait(id: string, request: PortraitRequest): Promise<LibraryCharacter> {
    return call(`/${encodeURIComponent(id)}/portrait/generate`, {
      method: 'POST',
      body: JSON.stringify(request),
      timeoutMs: PORTRAIT_TIMEOUT_MS,
    })
  },
  uploadPortrait(id: string, file: File): Promise<LibraryCharacter> {
    return call(`/${encodeURIComponent(id)}/portrait/upload`, { method: 'POST', body: fileBody(file) })
  },
  /** Downloads the character as a `.twe` file. */
  async exportBundle(id: string): Promise<void> {
    const res = await apiFetch(`${BASE}/${encodeURIComponent(id)}/export`)
    if (!res.ok) throw await failure(res)
    const url = URL.createObjectURL(await res.blob())
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = downloadName(res)
    anchor.click()
    URL.revokeObjectURL(url)
  },
}

/** AI help for "My characters": no adventure, so no setting switch. */
export const libraryCharacterGenerator: CharacterGenerator = {
  withSetting: false,
  // No adventure, so no starting items: those come from each adventure's kit.
  parts: ['profile', 'stats', 'combat'],
  generate: (request) => characterLibraryService.generate(request),
  generateField: (request) => characterLibraryService.generateField(request),
  suggest: (request) => characterLibraryService.suggestIdea(request),
}
