/**
 * useApi — Thin wrapper around fetch() for TaleWeaver REST endpoints.
 *
 * All methods throw on non-2xx responses so callers can handle errors
 * with a simple try/catch.
 */
import type { TtsPreferences, TtsSlotName } from '@/types/tts'
import type {
  CharacterFieldRequest,
  CharacterGenerateRequest,
  CharacterIdeaRequest,
  GeneratedCharacter,
  HeroCast,
  HeroCastUpdate,
  HeroChoices,
  LibraryCharacter,
  PortraitDraftRequest,
} from '@/types/heroes'
import type {
  CreateAdventurePayload,
  GameSession,
  SessionCheckpoint,
  RestoreCheckpointResult,
  AdventureImportPayload,
  CatalogTile,
  AdventureTemplateSummary,
  StoryIdeaSuggestionPayload,
  StoryIdeaSuggestionResponse,
  BlueprintValidationResult,
  GeneratorSurprisePresetPayload,
  GeneratorSurprisePresetResponse,
  TtsVoiceList,
  VoiceMapFileFormat,
  VoiceMapImportResult,
  VoiceMapRow,
  VoiceMapTable,
  SpeechModelList,
  SpeechVoiceList,
  LeaderboardResponse,
  EarnedAward,
  TravelOptions,
  RegionSummary,
  Cutscene,
  CheckResult,
} from '@/types'
import { authState } from '@/store/auth'
import { configState } from '@/store/config'
import { apiFetch, buildApiUrl } from '@/services/http'
import type { ApiFetchInit } from '@/services/http'

/** Response of an adventure file import; `converted_from` is set when the file was older. */
export interface ImportResult {
  status?: string
  adventure_id?: string
  converted_from?: string
  format_version?: string
}

export interface PasswordPolicy {
  min_length: number
  requires_complexity: boolean
}

export interface BootstrapAuthConfig {
  password_login_enabled: boolean
  oidc: {
    enabled: boolean
    issuer_url: string
    client_id: string
    scopes: string[]
    auto_discover: boolean
    pkce_s256: boolean
    disable_password_login: boolean
    auto_approve_users: boolean
    username_claim: string
    email_claim: string
    name_claim: string
    client_secret_configured: boolean
  }
  mcp_oauth: {
    internal_enabled: boolean
    allow_dynamic_client_registration: boolean
    external_enabled: boolean
    external_issuer_url: string
    external_audience: string
    external_jwks_url: string
    external_client_id: string
    external_auto_provision: boolean
  }
}

export interface BootstrapStatus {
  has_admin: boolean
  has_users: boolean
  app_version: string
  password_policy?: PasswordPolicy
  auth?: BootstrapAuthConfig
}

export interface SequenceProgress {
  id?: string | null
  title: string
  exp_reward: number
  completed: boolean
  active: boolean
}

export interface PlayerSessionSummary {
  game_id: string
  template_id?: string | null
  adventure_title: string
  image_url?: string | null
  avatar_name?: string | null
  avatar_image?: string | null
  status: 'active' | 'archived' | 'completed' | 'game_over' | string
  status_note?: string | null
  xp: number
  sequences: SequenceProgress[]
  sequences_completed: number
  sequences_total: number
  created_at?: string | null
  updated_at?: string | null
  last_played_at?: string | null
}

export type PlayerSessionStatus = 'active' | 'completed' | 'game_over' | 'archived'
export type PlayerSessionSort = 'recent' | 'oldest' | 'title' | 'xp'
export type PlayerSessionCounts = Record<PlayerSessionStatus | 'all', number>

export interface PlayerSessionQuery {
  status?: PlayerSessionStatus | null
  search?: string
  sort?: PlayerSessionSort
  limit?: number
  offset?: number
}

export interface PlayerSessionPage {
  items: PlayerSessionSummary[]
  /** Sessions matching status filter and search. */
  total: number
  /** Per status for the search alone (filter chip numbers). */
  counts: PlayerSessionCounts
  /** Per status without any filter (profile stats). */
  totals: PlayerSessionCounts
}

export type KeyPolicy = 'server' | 'user_optional' | 'user_required' | 'disabled'

const DEFAULT_REQUEST_TIMEOUT_MS = 45000
export type KeySource = 'server' | 'personal' | 'missing' | 'disabled'
export type KeyPolicyMap = Record<string, KeyPolicy>

export interface PersonalKeyProvider {
  id: string
  name: string
  policy: KeyPolicy
  can_store_key: boolean
  has_personal_key: boolean
  source: KeySource
}

export interface MyApiKeysResponse {
  providers: PersonalKeyProvider[]
  personal_keys_allowed: boolean
  verified?: boolean
}

export interface KeyPolicyResponse {
  policy: KeyPolicyMap
  providers: Array<{ id: string, name: string }>
  policies: KeyPolicy[]
}

class ApiError extends Error {
  status: number
  /**
   * Full parsed response body, if the server returned JSON. Useful for
   * surfacing structured details such as `conflict_info` on 409 responses
   * (e.g. when re-importing an already-existing adventure).
   */
  body: Record<string, unknown> | null

  constructor(status: number, message: string, body: Record<string, unknown> | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }
}

interface SettingsResponse {
  app_version?: string
  keys: Record<string, { masked: string; is_env: boolean }>
  llm_settings: Record<string, unknown>
  t2i_settings: Record<string, unknown>
  game_settings: Record<string, unknown>
  is_llm_configured: boolean
  is_t2i_configured: boolean
  missing_personal_keys?: Array<{ id: string, reason: 'missing' | 'disabled', message: string }>
  image_styles_catalog: CatalogTile[]
  tone_catalog: CatalogTile[]
  tts_settings: Record<string, unknown>
  /** Per-slot behaviour of the speech setup (provider, browser speech, streaming, tags). */
  tts_slots?: Record<string, { provider: string; browser: boolean; streaming: boolean; vocal_tags: boolean }>
}

export type ModelKind = 'llm' | 'image'

export interface ProviderModelList {
  provider: string
  kind: ModelKind
  /** live: from the provider API; static: built-in list (no listing API); fallback: built-in after an error */
  source: 'live' | 'static' | 'fallback'
  error: string | null
  models: { id: string; label: string }[]
}

export type SetupWizardState ='pending' | 'skipped' | 'dismissed' | 'completed'

export interface SetupWizardStatus {
  state: SetupWizardState
  visuals_opt_out: boolean
}

// Use absolute backend URL during local development to avoid proxy/cache timing
// issues (Vite already proxies `/api` to the backend, but in some dev setups
// the relative proxy can lead to empty responses on initial load). In
// production we keep the relative `/api` base so the server can serve the
// frontend and backend from the same origin.
async function request<T>(path: string, init?: ApiFetchInit): Promise<T> {
  const headers = new Headers(init?.headers)
  
  if (!(init?.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  
  if (authState.token) {
    headers.set('Authorization', `Bearer ${authState.token}`)
  }

  try {
    const res = await apiFetch(path, {
      ...init,
      headers,
      timeoutMs: init?.timeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS,
    })
    
    // If we get here, the server at least responded
    configState.isBackendReachable = true
    configState.lastErrorMessage = ''

    if (!res.ok) {
      const bodyText = await res.text()
      let detail = bodyText
      let parsed: Record<string, unknown> | null = null
      try {
        const candidate = JSON.parse(bodyText)
        if (candidate && typeof candidate === 'object' && !Array.isArray(candidate)) {
          parsed = candidate as Record<string, unknown>
          if (typeof parsed.detail === 'string') {
            detail = parsed.detail
          }
        }
      } catch {
        // Keep plain-text fallback when response is not JSON.
      }
      if (res.status === 401 && authState.isAuthenticated) {
         // Token might have expired
         window.dispatchEvent(new CustomEvent('auth-unauthorized'))
      }

      // If it's a 500 error, we might want to flag it as a backend issue too
      if (res.status >= 500) {
        configState.isBackendReachable = false
        configState.lastErrorMessage = `Server Error (${res.status}): ${detail}`
      }

      throw new ApiError(res.status, detail, parsed)
    }
    // 204 No Content has no body
    if (res.status === 204) return undefined as T
    return res.json() as Promise<T>
  } catch (err: any) {
    // If it's not already an API error (thrown above), it's likely a network error
    if (!(err instanceof ApiError)) {
      configState.isBackendReachable = false
      configState.lastErrorMessage = err.message || 'Network Error'
    }
    throw err
  }
}

async function requestBlob(path: string, init?: ApiFetchInit): Promise<Blob> {
  const headers = new Headers(init?.headers)
  
  if (authState.token) {
    headers.set('Authorization', `Bearer ${authState.token}`)
  }

  try {
    const res = await apiFetch(path, {
      ...init,
      headers,
      timeoutMs: init?.timeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS,
    })
    
    configState.isBackendReachable = true
    configState.lastErrorMessage = ''

    if (!res.ok) {
      const bodyText = await res.text()
      let detail = bodyText
      let parsed: Record<string, unknown> | null = null
      try {
        const candidate = JSON.parse(bodyText)
        if (candidate && typeof candidate === 'object' && !Array.isArray(candidate)) {
          parsed = candidate as Record<string, unknown>
          if (typeof parsed.detail === 'string') {
            detail = parsed.detail
          }
        }
      } catch {
        // Keep plain-text fallback when response is not JSON.
      }
      if (res.status === 401 && authState.isAuthenticated) {
         window.dispatchEvent(new CustomEvent('auth-unauthorized'))
      }

      if (res.status >= 500) {
        configState.isBackendReachable = false
        configState.lastErrorMessage = `Server Error (${res.status}): ${detail}`
      }

      throw new ApiError(res.status, detail, parsed)
    }
    return res.blob()
  } catch (err: any) {
    if (!(err instanceof ApiError)) {
      configState.isBackendReachable = false
      configState.lastErrorMessage = err.message || 'Network Error'
    }
    throw err
  }
}

export const GENERATION_SAYINGS: string[] = [
  "Weaving the fabric of time...",
  "Laying the narrative bricks...",
  "Summoning the lore master...",
  "Untangling plot threads...",
  "Brewing dramatic tension...",
  "Polishing the plot twists...",
  "Calibrating the moral compass...",
  "Consulting the oracle...",
  "Rolling for initiative...",
  "Spawning existential dread...",
  "Manifesting destiny...",
  "Sprinkling plot armor...",
  "Bribing the dice gods...",
  "Aligning the cosmic narrative...",
  "Loading questionable life choices...",
  "Generating witty banter...",
  "Forging epic loot...",
  "Planting Chekhov's guns...",
  "Feeding the plot holes...",
  "Constructing elaborate backstories...",
  "Tuning the suspension of disbelief...",
  "Gathering the narrative fluff...",
  "Awakening dormant subplots...",
  "Distilling pure character motivation...",
  "Simulating dramatic pauses...",
  "Encrypting ancient secrets...",
  "Rendering atmospheric fog...",
  "Populating the rogue's gallery...",
  "Calculating the odds of survival...",
  "Infusing maximum angst...",
  "Assembling the McGuffin...",
  "Choreographing the final showdown...",
  "Sanding down the rough edges of reality...",
  "Hiding the Easter eggs...",
  "Drafting the villain's monologue...",
  "Stocking the local tavern...",
  "Checking for narrative consistency... (just kidding)",
  "Unleashing the plot hounds...",
  "Stretching the limits of credibility...",
  "Foreshadowing impending doom...",
  "Generating random encounters...",
  "Optimizing the hero's journey...",
  "Compiling the ancient prophecies...",
  "Debugging the magic system...",
  "Translating forgotten languages...",
  "Preparing the deus ex machina...",
  "Adjusting the dramatic irony...",
  "Crafting emotional baggage...",
  "Initializing the call to adventure...",
  "Downloading common sense (Error 404)...",
  "Resurrecting deleted scenes...",
  "Bargaining with the narrator...",
  "Quantifying the power of friendship...",
  "Inflating the villain's ego...",
  "Spilling ink on the spacetime continuum...",
  "Herding the background characters...",
  "Sharpening the cliffhangers...",
  "Concocting questionable potions...",
  "Dusting off the ancient tomes...",
  "Applying dramatic filters...",
  "Calculating the velocity of an unladen swallow...",
  "Rehearsing the bard's terrible songs...",
  "Placing the mimic in a totally obvious spot...",
  "Fleshing out the red herrings...",
  "Hiring extra goblin extras...",
  "Ensuring the tavern is adequately sketchy...",
  "Knitting the fabric of reality...",
  "Summoning an unnecessary plot twist...",
  "Rolling a nat 20 on worldbuilding...",
  "Bribing the local guards...",
  "Generating arbitrary lore dumps...",
  "Concealing the invisible walls...",
  "Testing the structural integrity of the fourth wall...",
  "Stocking the dungeons with questionable loot...",
  "Filing paperwork for the magic system...",
  "Re-routing the hero's journey...",
  "Waking up the sleeping dragons...",
  "Polishing the MacGuffin until it shines...",
  "Sprinkling in some existential crisis...",
  "Balancing the karma scales...",
  "Writing checks the plot can't cash...",
  "Untangling the spaghetti code of destiny...",
  "Pre-heating the volcano lair...",
  "Oiling the trapdoors...",
  "Planting the seeds of betrayal...",
  "Consulting the alignments chart...",
  "Tuning the boss battle music...",
  "Patching reality leaks...",
  "Casting 'Summon Narrative Cohesion'...",
  "Inventing words for the fantasy lexicon...",
  "Assigning tragic backstories...",
  "Waiting for the wizard (who is never late)...",
  "Sweeping the dungeon floors...",
  "Over-complicating the puzzle locks...",
  "Charging the crystal ball...",
  "Checking the hero's inventory capacity...",
  "Spraying anti-cliché repellent...",
  "Loading the 'happily ever after' contingency...",
  "Convincing the NPCs they have free will...",
  "Measuring the depth of the rabbit hole..."
]

function toVoiceMapCells(items: VoiceMapRow[]): Array<Pick<VoiceMapRow, 'id' | 'google' | 'custom_openai'>> {
  return items.map(({ id, google, custom_openai }) => ({ id, google, custom_openai }))
}

export const api = {
  /** Fetches all players ranked by XP, awards and quest outcomes. */
  getLeaderboard(): Promise<LeaderboardResponse> {
    return request<LeaderboardResponse>('/leaderboard')
  },

  /** Fetches the awards earned by another player. */
  getPlayerAwards(userId: string): Promise<EarnedAward[]> {
    return request<EarnedAward[]>(`/leaderboard/player/${encodeURIComponent(userId)}/awards`)
  },

  /** Manually trigger import of example adventures (samples). */
  importExamples(): Promise<{ status: string; message: string }> {
    return request('/adventures/import-examples', { method: 'POST' })
  },

  /** Loads the default adventures from the online library, once per user. */
  importDefaults(): Promise<{ status: 'success' | 'skipped' | 'unavailable'; message: string }> {
    return request('/adventures/import-defaults', { method: 'POST', timeoutMs: 180000 })
  },

  /** Loads the default adventures again and replaces the user's copies. */
  reimportDefaults(): Promise<{ status: string; message: string }> {
    return request('/adventures/reimport-defaults', { method: 'POST', timeoutMs: 180000 })
  },

  /** Check for conflicts before restoring defaults. */
  checkDefaults(): Promise<{ available_imports: Array<{ title: string; origin_id?: string; already_exists: boolean }> }> {
    return request('/adventures/check-defaults', { method: 'GET' })
  },

  /** Check for conflicts before importing examples. */
  checkExamples(): Promise<{ available_imports: Array<{ title: string; origin_id?: string; already_exists: boolean }> }> {
    return request('/adventures/check-examples', { method: 'GET' })
  },

  /** Lists all game sessions. */
  listAdventures(): Promise<GameSession[]> {
    return request<GameSession[]>('/adventures/sessions')
  },

  /** Lists all game sessions (explicit endpoint). */
  listSessions(): Promise<GameSession[]> {
    return request<GameSession[]>('/adventures/sessions')
  },

  /** Lists all adventure templates for management. */
  listAdventureTemplates(): Promise<AdventureTemplateSummary[]> {
    return request<AdventureTemplateSummary[]>('/adventures/templates')
  },

  /** Updates an adventure template to the latest version found in /adventures. */
  upgradeAdventureTemplate(templateId: string): Promise<{ status: string; message: string; template_id: string; new_version?: string }> {
    return request(`/adventures/templates/${templateId}/update`, { method: 'POST' })
  },

  /** Updates all adventure templates that have newer versions in /adventures. */
  updateAllAdventureTemplates(): Promise<{ status: string; updated_count: number; updated_titles: string[]; errors: string[] }> {
    return request('/adventures/templates/update-all', { method: 'POST' })
  },

  /** Migrates a legacy adventure template to the current sequence-supported format. */
  migrateAdventureTemplate(templateId: string): Promise<{ success: boolean; status: string; message: string; template_id: string; has_sequences: boolean; is_legacy_format: boolean; can_start: boolean }> {
    return request(`/adventures/templates/${templateId}/migrate`, { method: 'POST' })
  },

  /**
   * Starts a session for a template, optionally with a chosen hero (see getHeroes);
   * `redrawPortrait` redraws a library hero's portrait in the adventure's style.
   */
  startSessionForTemplate(templateId: string, heroId?: string | null, redrawPortrait = false): Promise<{ game_id: string; template_id: string; adventure_id: string; avatar_id: string }> {
    const body = heroId ? { hero_id: heroId, ...(redrawPortrait ? { redraw_portrait: true } : {}) } : null
    return request(`/adventures/${templateId}/sessions/start`, {
      method: 'POST',
      ...(body ? { body: JSON.stringify(body) } : {}),
    })
  },

  /** The heroes a session of this adventure can start with (selection mode and hero cards). */
  getHeroes(templateId: string): Promise<HeroChoices> {
    return request(`/adventures/${templateId}/heroes`)
  },

  /** AI sheet (profile and stats) for a new own character created on the selection screen. */
  generateNewHero(templateId: string, payload: CharacterGenerateRequest): Promise<GeneratedCharacter> {
    return request(`/adventures/${templateId}/heroes/generate`, {
      method: 'POST',
      body: JSON.stringify(payload),
      timeoutMs: 120000,
    })
  },

  /** Draws a draft portrait of an unsaved new hero in the adventure's style; `replace` is deleted. */
  async drawHeroPortraitDraft(templateId: string, payload: PortraitDraftRequest): Promise<string> {
    const res = await request<{ profile_image: string }>(`/adventures/${templateId}/heroes/portrait`, {
      method: 'POST',
      body: JSON.stringify(payload),
      timeoutMs: 180000,
    })
    return res.profile_image
  },

  /** Moves a draft portrait onto the library character the player just saved. */
  keepHeroPortraitDraft(templateId: string, characterId: string, profileImage: string): Promise<LibraryCharacter> {
    return request(`/adventures/${templateId}/heroes/portrait/keep`, {
      method: 'POST',
      body: JSON.stringify({ character_id: characterId, profile_image: profileImage }),
    })
  },

  /** Deletes a draft portrait nobody kept. */
  async discardHeroPortraitDraft(templateId: string, profileImage: string): Promise<void> {
    await request(`/adventures/${templateId}/heroes/portrait/discard`, {
      method: 'POST',
      body: JSON.stringify({ profile_image: profileImage }),
    })
  },

  /** AI description idea for a new own character on the selection screen. */
  async suggestNewHeroIdea(templateId: string, payload: CharacterIdeaRequest): Promise<string> {
    const res = await request<{ text: string }>(`/adventures/${templateId}/heroes/idea`, {
      method: 'POST',
      body: JSON.stringify(payload),
      timeoutMs: 120000,
    })
    return res.text
  },

  /** AI sheet for a hero preset; nothing is stored. */
  generateHero(templateId: string, payload: CharacterGenerateRequest): Promise<GeneratedCharacter> {
    return request(`/adventures/${templateId}/editor/heroes/generate`, {
      method: 'POST',
      body: JSON.stringify(payload),
      timeoutMs: 120000,
    })
  },

  /** One AI written field of a hero preset. */
  generateHeroField(templateId: string, payload: CharacterFieldRequest): Promise<GeneratedCharacter> {
    return request(`/adventures/${templateId}/editor/heroes/generate-field`, {
      method: 'POST',
      body: JSON.stringify(payload),
      timeoutMs: 120000,
    })
  },

  /** AI description idea for a hero preset. */
  async suggestHeroIdea(templateId: string, payload: CharacterIdeaRequest): Promise<string> {
    const res = await request<{ text: string }>(`/adventures/${templateId}/editor/heroes/idea`, {
      method: 'POST',
      body: JSON.stringify(payload),
      timeoutMs: 120000,
    })
    return res.text
  },

  /** Stores the adventure's hero presets, selection settings and starting kit extras. */
  saveHeroCast(templateId: string, payload: HeroCastUpdate): Promise<HeroCast> {
    return request(`/adventures/${templateId}/editor/heroes`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    })
  },

  /** Deletes one game session but keeps the template. */
  deleteSession(gameId: string): Promise<{ status: string; game_id: string }> {
    return request(`/adventures/sessions/${gameId}`, { method: 'DELETE' })
  },

  /** Creates a copy of an existing session. */
  copySession(gameId: string): Promise<{ game_id: string }> {
    return request(`/adventures/sessions/${gameId}/copy`, { method: 'POST' })
  },

  /** Pauses a session via template-scoped route. */
  pauseSession(templateId: string): Promise<{ status: string; game_id: string }> {
    return request(`/adventures/${templateId}/pause`, { method: 'POST' })
  },

  /** Resumes a session via template-scoped route. */
  resumeSession(templateId: string): Promise<{ status: string; game_id: string }> {
    return request(`/adventures/${templateId}/resume`, { method: 'POST' })
  },

  /** Hard-resets a session via template-scoped route. */
  resetSession(templateId: string): Promise<{ status: string; message: string }> {
    return request(`/adventures/${templateId}/reset`, { method: 'POST' })
  },

  /** Marks one readable text log as read within a session. */
  markTextLogRead(gameId: string, entityId: string): Promise<{ status: string; entity_id: string; is_read: boolean }> {
    return request(`/adventures/${gameId}/text-logs/${encodeURIComponent(entityId)}/read`, { method: 'POST' })
  },

  /** Translates text using the session's configured small model into the requested target language. */
  translateSessionText(gameId: string, payload: { text: string; language: string }): Promise<{ translated_text: string; language: string }> {
    return request(`/adventures/${gameId}/translate-text`, {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  /** Looks up one word in its sentence context in the player's target language. */
  lookupWord(
    gameId: string,
    payload: { word: string; sentence: string; target_language: string },
  ): Promise<{ word: string; meaning: string; base_form: string; part_of_speech: string; target_language: string }> {
    return request(`/adventures/${gameId}/lookup-word`, {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  /** Attempts to unlock one container with a submitted access code. */
  unlockContainerWithCode(gameId: string, entityId: string, code: string): Promise<{ status: string; entity_id: string; locked: boolean }> {
    return request(`/adventures/${gameId}/containers/${encodeURIComponent(entityId)}/unlock-code`, {
      method: 'POST',
      body: JSON.stringify({ code }),
    })
  },

  /** Rolls one die instantly (`/roll [sides]`); the result is stored as a system message. */
  rollDie(gameId: string, args: string): Promise<{ id: string; role: 'system'; content: string; scene_id?: string | null; sequence_id?: string | null }> {
    return request(`/adventures/${gameId}/roll`, {
      method: 'POST',
      body: JSON.stringify({ args }),
    })
  },

  /** Attempts to unlock one container using a key item from inventory. */
  unlockContainerWithItem(gameId: string, entityId: string, itemId: string): Promise<{ status: string; entity_id: string; locked: boolean }> {
    return request(`/adventures/${gameId}/containers/${encodeURIComponent(entityId)}/unlock-item`, {
      method: 'POST',
      body: JSON.stringify({ item_id: itemId }),
    })
  },

  /** Unlocks an exit by validating a submitted access code. */
  unlockExitWithCode(gameId: string, exitId: string, code: string): Promise<{ status: string; exit_id: string; is_locked: boolean }> {
    return request(`/adventures/${gameId}/exits/${encodeURIComponent(exitId)}/unlock-code`, {
      method: 'POST',
      body: JSON.stringify({ code }),
    })
  },

  /** Unlocks an exit when the player possesses the required key item. */
  unlockExitWithItem(gameId: string, exitId: string, itemId: string): Promise<{ status: string; exit_id: string; is_locked: boolean }> {
    return request(`/adventures/${gameId}/exits/${encodeURIComponent(exitId)}/unlock-item`, {
      method: 'POST',
      body: JSON.stringify({ item_id: itemId }),
    })
  },

  /** Unlocks an exit directly (evaluating deterministic unlock_expression if configured). */
  unlockExit(gameId: string, exitId: string): Promise<{ status: string; exit_id: string; is_locked: boolean }> {
    return request(`/adventures/${gameId}/exits/${encodeURIComponent(exitId)}/unlock`, {
      method: 'POST',
    })
  },

  /** Unlocks a container directly (evaluating deterministic unlock_expression if configured). */
  unlockContainer(gameId: string, entityId: string): Promise<{ status: string; entity_id: string; locked: boolean }> {
    return request(`/adventures/${gameId}/containers/${encodeURIComponent(entityId)}/unlock`, {
      method: 'POST',
    })
  },

  /** Regions the author built after this session started. */
  getSessionExpansion(gameId: string): Promise<{ pending: RegionSummary[] }> {
    return request(`/adventures/${gameId}/expansion`)
  },

  /** Adds every pending region to the session; progress stays as it is. */
  applySessionExpansion(gameId: string): Promise<{ added: RegionSummary[] }> {
    return request(`/adventures/${gameId}/expansion`, { method: 'POST', body: JSON.stringify({}) })
  },

  /** Unlocked fast travel points with route time, or why travel is blocked. */
  getTravelOptions(gameId: string): Promise<TravelOptions> {
    return request(`/adventures/${gameId}/travel/options`)
  },

  /** Moves the player through an unlocked exit to the target scene. */
  traverseExit(gameId: string, exitId: string): Promise<{ status: string; exit_id: string; scene_id: string }> {
    return request(`/adventures/${gameId}/exits/${encodeURIComponent(exitId)}/traverse`, {
      method: 'POST',
      body: JSON.stringify({}),
    })
  },

  /** Flips a switch to a target state by providing the correct gate code. */
  flipSwitchWithCode(gameId: string, entityId: string, targetState: string, code: string): Promise<{ status: string; entity_id: string; switch_state: string }> {
    return request(`/adventures/${gameId}/switches/${encodeURIComponent(entityId)}/flip-code`, {
      method: 'POST',
      body: JSON.stringify({ target_state: targetState, code }),
    })
  },

  /** Flips a switch to a target state using a required item from inventory. */
  flipSwitchWithItem(gameId: string, entityId: string, targetState: string, itemId: string): Promise<{ status: string; entity_id: string; switch_state: string }> {
    return request(`/adventures/${gameId}/switches/${encodeURIComponent(entityId)}/flip-item`, {
      method: 'POST',
      body: JSON.stringify({ target_state: targetState, item_id: itemId }),
    })
  },


  /** Answers the choice dialog a script opened (tw.dialog.choose) and runs its handler. */
  chooseDialogOption(gameId: string, dialogId: string, index: number, language?: string): Promise<{ status: string; messages: string[]; continue_story?: boolean; check?: CheckResult | null }> {
    return request(`/adventures/${gameId}/dialog/choice`, {
      method: 'POST',
      body: JSON.stringify({ dialog_id: dialogId, index, language: language || undefined }),
    })
  },

  /** Confirms a shown cut-scene; returns the next queued one (or null). */
  markCutsceneSeen(gameId: string, token: string): Promise<{ cutscene: Cutscene | null }> {
    return request(`/adventures/${gameId}/cutscene/seen`, {
      method: 'POST',
      body: JSON.stringify({ token }),
    })
  },

  /** @deprecated Use listSessions() instead. */
  listGameSessions(): Promise<GameSession[]> {
    return request<GameSession[]>('/adventures/')
  },

  /** Creates a new adventure and returns the generated IDs. */
  createAdventure(payload: CreateAdventurePayload): Promise<{ game_id: string; adventure_id: string; avatar_id: string }> {
    return request('/adventures/', { method: 'POST', body: JSON.stringify(payload), timeoutMs: 180000 })
  },

  /** Checks the Story Idea blueprint tags (syntax, scripts, references) before generation. */
  validateStoryBlueprint(text: string): Promise<BlueprintValidationResult> {
    return request('/adventures/blueprint/validate', { method: 'POST', body: JSON.stringify({ text }), timeoutMs: 60000 })
  },

  /** Generates or improves title and story idea from user input. */
  suggestStoryIdea(payload: StoryIdeaSuggestionPayload): Promise<StoryIdeaSuggestionResponse> {
    return request('/adventures/story-idea/suggest', { method: 'POST', body: JSON.stringify(payload), timeoutMs: 60000 })
  },

  /** Generates a complete random adventure preset using the world-gen LLM. */
  generateSurprisePreset(payload?: GeneratorSurprisePresetPayload): Promise<GeneratorSurprisePresetResponse> {
    return request('/adventures/generator/surprise-me', {
      method: 'POST',
      body: JSON.stringify(payload || {}),
      timeoutMs: 60000,
    })
  },

  /** Returns a single adventure template details by ID. */
  getAdventure(templateId: string): Promise<any> {
    return request(`/adventures/${templateId}`)
  },

  /** Story idea and settings an own adventure was requested with ("Edit & retry" of a failed one). */
  getGenerationRequest(templateId: string): Promise<Record<string, any>> {
    return request(`/adventures/${templateId}/generation-request`)
  },

  /** Import an adventure JSON payload (parsed .adv) and open creation flow on the server. */
  importAdventure(payload: AdventureImportPayload): Promise<{ game_id: string; adventure_id: string; avatar_id: string }> {
    return request('/adventures/import', { method: 'POST', body: JSON.stringify(payload), timeoutMs: 120000 })
  },

  /** Duplicates an existing adventure template and its world blueprint. */
  duplicateAdventure(templateId: string, payload?: { title?: string }): Promise<any> {
    return request(`/adventures/${templateId}/duplicate`, {
      method: 'POST',
      body: JSON.stringify(payload || {}),
    })
  },

  /** Deletes an adventure by its ID. */
  deleteAdventure(adventureId: string): Promise<void> {
    return request(`/adventures/${adventureId}`, { method: 'DELETE' })
  },

  /** Updates an adventure template's metadata. */
  updateAdventureTemplate(templateId: string, payload: any): Promise<any> {
    return request(`/adventures/${templateId}`, { method: 'PATCH', body: JSON.stringify(payload) })
  },

  /** Saves an encrypted API key for a provider. */
  saveApiKey(provider: string, apiKey: string): Promise<{ status: string; message: string }> {
    return request('/settings/keys', {
      method: 'POST',
      body: JSON.stringify({ provider, api_key: apiKey }),
    })
  },

  /** Deletes an encrypted API key for a provider. */
  deleteApiKey(provider: string): Promise<{ status: string; message: string }> {
    return request(`/settings/keys/${provider}`, { method: 'DELETE' })
  },

  /** Lists a provider's models for a role; falls back to the built-in list with an error. */
  getProviderModels(
    provider: string,
    kind: ModelKind,
    options: { baseUrl?: string; refresh?: boolean } = {},
  ): Promise<ProviderModelList> {
    const params = new URLSearchParams({ provider, kind })
    if (options.baseUrl) params.set('base_url', options.baseUrl)
    if (options.refresh) params.set('refresh', 'true')
    return request(`/settings/models?${params.toString()}`, { timeoutMs: 30000 })
  },

  getLumigenOptions(): Promise<{
    profiles: Array<{ id: number | string; name: string; model?: string | null; aspect_ratio?: string | null }>
    categories: Array<{ id: number | string; name: string }>
    error?: string | null
  }> {
    return request('/settings/models/lumigen-options', { timeoutMs: 15000 })
  },

  /** Reads the setup wizard state of the current admin. */
  getSetupWizard(): Promise<SetupWizardStatus> {
    return request('/settings/setup-wizard')
  },

  /** Merges the given fields into the setup wizard state of the current admin. */
  updateSetupWizard(payload: Partial<SetupWizardStatus>): Promise<SetupWizardStatus> {
    return request('/settings/setup-wizard', { method: 'PUT', body: JSON.stringify(payload) })
  },

  /** Retrieves settings; callers can skip dynamic model discovery for lightweight reads. */
  getSettings(options?: { includeAvailableConstants?: boolean }): Promise<SettingsResponse> {
    const includeConstants = options?.includeAvailableConstants
    if (includeConstants === false) {
      return request('/settings?include_available_constants=false')
    }
    return request('/settings')
  },

  /** Saves admin-managed image style catalog. */
  saveImageStylesCatalog(items: CatalogTile[]): Promise<{ status: string; message: string }> {
    return request('/settings/image-styles', {
      method: 'POST',
      body: JSON.stringify({ items }),
    })
  },

  /** Saves admin-managed tone catalog. */
  saveToneCatalog(items: CatalogTile[]): Promise<{ status: string; message: string }> {
    return request('/settings/tones', {
      method: 'POST',
      body: JSON.stringify({ items }),
    })
  },

  /** Returns the URL for exporting an adventure as ADZ. */
  exportAdzUrl(adventureId: string): string {
    return buildApiUrl(`/adventures/${adventureId}/export/adz`)
  },

  /** Returns the URL for exporting an adventure as ADV (JSON blueprint). */
  exportAdvUrl(adventureId: string): string {
    return buildApiUrl(`/adventures/${adventureId}/export/adv`)
  },

  /** Downloads the adventure as ADZ (ZIP) bundle. */
  downloadAdventureAdz(adventureId: string): Promise<Blob> {
    return requestBlob(`/adventures/${adventureId}/export/adz`)
  },

  /** Downloads the adventure as ADV (JSON) manifest. */
  downloadAdventureAdv(adventureId: string): Promise<any> {
    return request(`/adventures/${adventureId}/export/adv`)
  },

  /** Import an ADZ file via FormData. */
  async importAdz(file: File, overwrite: boolean = false): Promise<ImportResult> {
    const formData = new FormData()
    formData.append('file', file)

    const url = `/adventures/import/adz${overwrite ? '?overwrite=true' : ''}`
    return request(url, {
      method: 'POST',
      body: formData,
      timeoutMs: 60000,
    })
  },

  /** Import an ADV blueprint file via FormData. */
  async importAdv(file: File, overwrite: boolean = false): Promise<ImportResult> {
    const formData = new FormData()
    formData.append('file', file)

    const url = `/adventures/import/adv${overwrite ? '?overwrite=true' : ''}`
    return request(url, {
      method: 'POST',
      body: formData,
      timeoutMs: 60000,
    })
  },

  /** Retrieves the generation status and potential errors for an adventure. */
  getAdventureStatus(adventureId: string): Promise<{ status: string; is_ready: boolean; error?: string; stats?: any }> {
    return request(`/adventures/${adventureId}/status`)
  },

  /** Retrieves the live detailed generation logs (history) for an adventure template. */
  getAdventureGenerationLogs(adventureId: string): Promise<{ logs: any[] }> {
    return request(`/adventures/${adventureId}/generation-logs`)
  },

  async getAdventureGenerationSayings(): Promise<string[]> {
    return GENERATION_SAYINGS
  },

  /** Cancels an active adventure generation. */
  cancelAdventure(adventureId: string): Promise<{ status: string }> {
    return request(`/adventures/${adventureId}/cancel`, { method: 'POST' })
  },

  /** Admin Settings */
  saveLlmSettings(payload: any): Promise<any> {
    return request('/settings/llm', { method: 'POST', body: JSON.stringify(payload) })
  },

  saveT2iSettings(payload: any): Promise<any> {
    return request('/settings/t2i', { method: 'POST', body: JSON.stringify(payload) })
  },

  saveGameSettings(payload: any): Promise<any> {
    return request('/settings/game', { method: 'POST', body: JSON.stringify(payload) })
  },

  saveTTSSettings(payload: any): Promise<any> {
    return request('/settings/tts', { method: 'POST', body: JSON.stringify(payload) })
  },

  generateTTS(payload: { text: string; scene_description?: string; adventure_id?: string; session_id?: string; title?: string; scene_name?: string; tone?: string; voice_override?: string; speaker_voices?: Record<string, string>; director_notes?: string; language?: string; slot?: TtsSlotName }): Promise<{ audio_url: string }> {
    return request('/tts/generate', { method: 'POST', body: JSON.stringify(payload), timeoutMs: 120000 })
  },

  /** Test sentence for one speech slot ("narration" = Game Master, "dialogue" = spoken lines). */
  testTTS(slot?: TtsSlotName): Promise<{ status: string; audio_url?: string; message?: string; browser?: boolean }> {
    const query = slot ? `?slot=${encodeURIComponent(slot)}` : ''
    return request(`/tts/test-connection${query}`, { method: 'POST', timeoutMs: 60000 })
  },

  /** Single-use token for streaming speech (ElevenLabs only; 409 otherwise). */
  prepareTtsStream(payload: { text: string; voice_override?: string; slot?: TtsSlotName }): Promise<{ token: string }> {
    return request('/tts/stream', { method: 'POST', body: JSON.stringify(payload), timeoutMs: 20000 })
  },

  /** Voices from the voice list; `provider` lists ElevenLabs voices before it is saved. */
  getTtsVoices(provider?: string): Promise<TtsVoiceList> {
    const query = provider ? `?provider=${encodeURIComponent(provider)}` : ''
    return request(`/tts/voices${query}`, { method: 'GET' })
  },

  /** Admin table: Google / OpenAI-compatible voice per voice of the voice list. */
  getVoiceMap(): Promise<VoiceMapTable> {
    return request('/settings/voice-map', { method: 'GET' })
  },

  saveVoiceMap(items: VoiceMapRow[]): Promise<{ status: string; items: VoiceMapRow[] }> {
    return request('/settings/voice-map', { method: 'PUT', body: JSON.stringify({ items: toVoiceMapCells(items) }) })
  },

  resetVoiceMap(): Promise<{ status: string; items: VoiceMapRow[] }> {
    return request('/settings/voice-map', { method: 'DELETE' })
  },

  /** Lays an import file over the edited table; nothing is saved until `saveVoiceMap`. */
  importVoiceMap(content: string, format: VoiceMapFileFormat, items: VoiceMapRow[]): Promise<VoiceMapImportResult> {
    return request('/settings/voice-map/import', {
      method: 'POST',
      body: JSON.stringify({ content, format, items: toVoiceMapCells(items) }),
    })
  },

  exportVoiceMap(format: VoiceMapFileFormat, items: VoiceMapRow[]): Promise<{ filename: string; content: string }> {
    return request('/settings/voice-map/export', {
      method: 'POST',
      body: JSON.stringify({ format, items: toVoiceMapCells(items) }),
    })
  },

  /** Models of the OpenAI-compatible speech server (admin); `baseUrl` checks one before saving. */
  getSpeechModels(baseUrl?: string): Promise<SpeechModelList> {
    const query = baseUrl ? `?base_url=${encodeURIComponent(baseUrl)}` : ''
    return request(`/tts/openai-compatible/models${query}`, { method: 'GET', timeoutMs: 20000 })
  },

  /** Voices of the OpenAI-compatible speech server for `model` (admin). */
  getSpeechVoices(baseUrl?: string, model?: string): Promise<SpeechVoiceList> {
    const params = new URLSearchParams()
    if (baseUrl) params.set('base_url', baseUrl)
    if (model) params.set('model', model)
    const query = params.toString() ? `?${params.toString()}` : ''
    return request(`/tts/openai-compatible/voices${query}`, { method: 'GET', timeoutMs: 20000 })
  },

  getElevenLabsModels(): Promise<Array<{ model_id: string, name: string }>> {
    return request('/settings/tts/elevenlabs-models', { method: 'GET' })
  },

  getOllamaModels(ollamaUrl?: string): Promise<{ models: string[] }> {
    const url = ollamaUrl
      ? `/settings/ollama-models?ollama_url=${encodeURIComponent(ollamaUrl)}`
      : '/settings/ollama-models'
    return request(url, { method: 'GET', timeoutMs: 30000 })
  },

  getStableDiffusionModels(sdUrl?: string): Promise<{ models: string[] }> {
    const url = sdUrl
      ? `/settings/stable-diffusion-models?stable_diffusion_url=${encodeURIComponent(sdUrl)}`
      : '/settings/stable-diffusion-models'
    return request(url, { method: 'GET', timeoutMs: 30000 })
  },

  getMinimaxModels(minimaxUrl?: string): Promise<{ models: string[] }> {
    const url = minimaxUrl
      ? `/settings/minimax-models?api_base=${encodeURIComponent(minimaxUrl)}`
      : '/settings/minimax-models'
    return request(url, { method: 'GET', timeoutMs: 30000 })
  },

  getLlmModels(provider: string, apiBase?: string): Promise<{ models: string[] }> {
    const params = new URLSearchParams({ provider })
    if (apiBase) params.set('api_base', apiBase)
    return request(`/settings/llm-models?${params.toString()}`, { method: 'GET', timeoutMs: 30000 })
  },

  /** Testing */
  testLlm(payload: any): Promise<any> {
    // Local models may need minutes to load: wait a little longer than the server does.
    const serverTimeout = payload.provider === 'custom_openai'
      ? payload.custom_openai_timeout
      : payload.request_timeout ?? (payload.provider === 'ollama' ? 300 : 0)
    const timeoutMs = Math.max(60, (Number(serverTimeout) || 0) + 30) * 1000
    return request('/settings/test-llm', { method: 'POST', body: JSON.stringify(payload), timeoutMs })
  },

  testVision(payload: any): Promise<any> {
    const timeoutMs = payload.provider === 'comfyui'
      ? (Math.min(3600, Math.max(1, Number(payload.comfyui_timeout) || 600)) + 30) * 1000
      : payload.provider === 'lumigen'
        ? (Math.min(3600, Math.max(5, Number(payload.lumigen_timeout) || 300)) + 30) * 1000
        : 180000
    return request('/settings/test-vision', { method: 'POST', body: JSON.stringify(payload), timeoutMs })
  },

  /** Catalog */
  /** Built-in defaults of the styles or tones catalog (admin only). */
  getCatalogDefaults(type: 'styles' | 'tones'): Promise<{ items: CatalogTile[] }> {
    return request(`/settings/catalog-defaults/${type}`)
  },

  /** Suggested image prompt for a catalog tile (small LLM, built-in template as fallback). */
  suggestCatalogPrompt(payload: {
    catalog_type: 'styles' | 'tones'
    name: string
    description?: string
    instruction?: string
  }): Promise<{ prompt: string; source: 'llm' | 'template' }> {
    return request('/settings/catalog/suggest-prompt', { method: 'POST', body: JSON.stringify(payload), timeoutMs: 60000 })
  },

  generateCatalogImage(payload: any): Promise<any> {
    return request('/settings/catalog/generate', { method: 'POST', body: JSON.stringify(payload), timeoutMs: 180000 })
  },

  async uploadCatalogImage(formData: FormData): Promise<any> {
    const res = await apiFetch('/settings/catalog/upload', {
      method: 'POST',
      body: formData,
      timeoutMs: 20000,
    })
    if (!res.ok) throw new Error('Upload failed')
    return res.json()
  },

  /** --- AUTH & USER MGMT --- **/

  login(username: string, password: string, rememberMe = false): Promise<{ access_token: string; token_type: string }> {
    const params = new URLSearchParams()
    params.append('username', username)
    params.append('password', password)
    params.append('remember_me', String(rememberMe))
    return request('/auth/token', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: params
    })
  },

  exchangeOidcCode(code: string): Promise<{ access_token: string; token_type: string }> {
    return request('/auth/oidc/exchange', { method: 'POST', body: JSON.stringify({ code }) })
  },

  getOAuthPending(requestId: string): Promise<any> {
    return request(`/oauth/authorize/pending/${encodeURIComponent(requestId)}`)
  },

  decideOAuthPending(payload: { request_id: string; csrf_token: string; approve: boolean }): Promise<{ redirect_to: string }> {
    return request('/oauth/authorize/decision', { method: 'POST', body: JSON.stringify(payload) })
  },

  register(payload: { username: string; email: string; password: string }): Promise<{ message: string }> {
    return request('/auth/register', { method: 'POST', body: JSON.stringify(payload) })
  },

  getMe(): Promise<any> {
    return request('/auth/me')
  },

  getBootstrapStatus(init?: ApiFetchInit): Promise<BootstrapStatus> {
    return request('/auth/bootstrap-status', init)
  },

  recoverPasswordWithCode(payload: { username: string; recovery_code: string; new_password: string; remember_me?: boolean }): Promise<{ access_token: string; token_type: string }> {
    return request('/auth/recover', { method: 'POST', body: JSON.stringify(payload) })
  },

  completeAccountReset(payload: { token: string; new_password: string }): Promise<{ access_token: string; token_type: string }> {
    return request('/auth/reset-password', { method: 'POST', body: JSON.stringify(payload) })
  },

  regenerateMyRecoveryCodes(currentPassword: string): Promise<{ codes: string[] }> {
    return request('/users/me/recovery-codes', {
      method: 'POST',
      body: JSON.stringify({ current_password: currentPassword }),
    })
  },

  updateMyPreferences(payload: {
    default_language?: string | null
    tts_preferences?: TtsPreferences
    clock_format?: 'adventure' | '24h' | '12h'
    music_enabled?: boolean
    content_credits?: { copyright: string; license: string; license_url: string }
  }): Promise<any> {
    return request('/users/me/preferences', { method: 'PUT', body: JSON.stringify(payload) })
  },

  getMySessions(query: PlayerSessionQuery = {}): Promise<PlayerSessionPage> {
    const params = new URLSearchParams()
    if (query.status) params.set('status', query.status)
    if (query.search?.trim()) params.set('search', query.search.trim())
    if (query.sort) params.set('sort', query.sort)
    if (query.limit) params.set('limit', String(query.limit))
    if (query.offset) params.set('offset', String(query.offset))
    const qs = params.toString()
    return request(`/users/me/sessions${qs ? `?${qs}` : ''}`)
  },

  createPasswordResetLink(userId: string): Promise<{ token: string; expires_in_hours: number }> {
    return request(`/users/${userId}/password-reset-link`, { method: 'POST' })
  },

  setupRootAdmin(payload: any): Promise<any> {
    return request('/auth/setup-root', { method: 'POST', body: JSON.stringify(payload) })
  },

  getMyApiKeys(): Promise<MyApiKeysResponse> {
    return request('/users/me/api-keys')
  },

  storeMyApiKey(provider: string, apiKey: string): Promise<MyApiKeysResponse> {
    return request(`/users/me/api-keys/${encodeURIComponent(provider)}`, {
      method: 'PUT',
      body: JSON.stringify({ api_key: apiKey }),
      timeoutMs: 30000,
    })
  },

  deleteMyApiKey(provider: string): Promise<MyApiKeysResponse> {
    return request(`/users/me/api-keys/${encodeURIComponent(provider)}`, { method: 'DELETE' })
  },

  getKeyPolicy(): Promise<KeyPolicyResponse> {
    return request('/settings/key-policy')
  },

  updateKeyPolicy(policy: KeyPolicyMap): Promise<{ status: string, policy: KeyPolicyMap }> {
    return request('/settings/key-policy', { method: 'PUT', body: JSON.stringify({ policy }) })
  },

  updateUserKeyPolicy(userId: string, policy: KeyPolicyMap): Promise<{ status: string, overrides: KeyPolicyMap }> {
    return request(`/users/${encodeURIComponent(userId)}/key-policy`, {
      method: 'PUT',
      body: JSON.stringify({ policy }),
    })
  },

  listUsers(): Promise<any[]> {
    return request('/users')
  },

  createUser(payload: any): Promise<any> {
    return request('/users', { method: 'POST', body: JSON.stringify(payload) })
  },

  updateUser(userId: string, payload: any): Promise<any> {
    return request(`/users/${userId}`, { method: 'PUT', body: JSON.stringify(payload) })
  },

  activateUser(userId: string): Promise<any> {
    return request(`/users/${userId}/activate`, { method: 'POST' })
  },

  deleteUser(userId: string): Promise<void> {
    return request(`/users/${userId}`, { method: 'DELETE' })
  },

  async uploadProfileImage(file: File): Promise<any> {
    const formData = new FormData()
    formData.append('file', file)
    
    try {
      const response = await request('/users/me/profile-image', {
        method: 'POST',
        body: formData
      })
      return response
    } catch (error) {
      console.error('API uploadProfileImage error:', error)
      throw error
    }
  },

  updateMyBio(bio: string): Promise<any> {
    return request('/users/me/bio', {
      method: 'PUT',
      body: JSON.stringify({ bio })
    })
  },

  generateMyBio(): Promise<{ bio: string }> {
    return request('/users/me/bio/generate', { method: 'POST', timeoutMs: 60000 })
  },

  async generateMyProfileImage(bio?: string): Promise<any> {
    const body = bio !== undefined ? JSON.stringify({ bio }) : undefined
    
    try {
      const response = await request('/users/me/profile-image/generate', { method: 'POST', body, timeoutMs: 180000 })
      return response
    } catch (error) {
      console.error('API generateMyProfileImage error:', error)
      throw error
    }
  },

  updateMyCredentials(payload: { current_password: string; username?: string; password?: string; remember_me?: boolean }): Promise<{ user: any; access_token?: string; token_type?: string }> {
    return request('/users/me/credentials', {
      method: 'PUT',
      body: JSON.stringify(payload),
    })
  },

  /** Updates a session note, status, memory turn limit, or compression toggle. */
  updateSession(gameId: string, payload: { status?: string | null; status_note?: string | null; max_memory_turns?: number; enable_history_compression?: boolean; narration_style?: string; ui_skin?: string; tts_auto_speak?: TtsPreferences; npc_chatter?: boolean; silent_protagonist?: boolean }): Promise<GameSession> {
    return request(`/adventures/sessions/${gameId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    })
  },

  /** Lists session timeline checkpoints (max newest five). */
  listSessionCheckpoints(gameId: string): Promise<SessionCheckpoint[]> {
    return request(`/adventures/sessions/${gameId}/checkpoints`)
  },

  /** Restores a session to the selected checkpoint and truncates future chat history. */
  restoreSessionCheckpoint(gameId: string, checkpointId: string): Promise<RestoreCheckpointResult> {
    return request(`/adventures/sessions/${gameId}/checkpoints/${checkpointId}/restore`, {
      method: 'POST',
    })
  },

  /** Downloads the session as ADS (ZIP) bundle. */
  downloadSessionAds(gameId: string): Promise<Blob> {
    return requestBlob(`/adventures/sessions/${gameId}/export`)
  },

  /** Imports a session from ADS ZIP file. */
  async importSession(file: File): Promise<{ status: string; game_id: string; message: string }> {
    const formData = new FormData()
    formData.append('file', file)
    return request('/adventures/sessions/import', {
      method: 'POST',
      body: formData,
      timeoutMs: 60000,
    })
  },

  transcribeAudio(fileBlob: Blob): Promise<{ text: string }> {
    const formData = new FormData()
    formData.append('file', fileBlob, 'audio.wav')
    return request('/stt/transcribe', {
      method: 'POST',
      body: formData,
      timeoutMs: 60000,
    })
  },

  getSttStatus(): Promise<{ model_name: string; status: 'not_loaded' | 'loading' | 'loaded' | 'error' }> {
    return request('/stt/status', {
      method: 'GET',
    })
  },

  preloadSttModel(): Promise<{ model_name: string; status: 'not_loaded' | 'loading' | 'loaded' | 'error' }> {
    return request('/stt/preload', {
      method: 'POST',
    })
  }
}
