import { ref } from 'vue'
import { api } from '@/composables/useApi'
import { audioService } from '@/services/audioService'
import { catalogService } from '@/services/catalogService'
import { refreshConfig } from '@/store/config'
import { invalidateProviderModels } from '@/store/providerModels'
import { ELEVENLABS_VOICE_DEFAULTS } from '@/utils/elevenLabsVoiceSettings'

/**
 * SettingsService manages all admin configuration:
 * - API provider keys and authentication
 * - LLM (Intelligence) model configuration
 * - Text-to-Image (T2I) visual preferences
 * - Text-to-Speech (TTS) audio settings
 * - Game settings (clock format, date format)
 *
 * All settings are fetched from the backend on initialization and saved back
 * when the user submits changes. The service also maintains backend constants
 * (available providers, predefined models).
 */
class SettingsService {
  // ============ CONFIGURATION STATE ============
  configuredKeys = ref<Record<string, { masked: string; is_env: boolean }>>({})

  // Forms for configuration sections
  llmForm = ref({
    small_model: '',
    small_model_provider: 'openai',
    small_max_tokens: 12288,
    small_enable_thinking: false,
    small_max_thinking_tokens: 1024,
    small_openrouter_provider: '',

    complex_model: '',
    complex_model_provider: 'openai',
    complex_max_tokens: 24576,
    complex_enable_thinking: false,
    complex_max_thinking_tokens: 1024,
    complex_openrouter_provider: '',

    generator_model: '',
    generator_model_provider: 'openai',
    generator_max_tokens: 32768,
    generator_enable_thinking: false,
    generator_max_thinking_tokens: 1024,
    generator_openrouter_provider: '',

    play_agent_model: '',
    play_agent_model_provider: 'openai',
    play_agent_monkey_mode: false,
    play_agent_allow_walkthrough: true,
    play_agent_step_by_step: false,
    play_agent_openrouter_provider: '',
    play_agent_personality: 'casual',
    play_agent_custom_personality: '',

    compression_model: '',
    compression_model_provider: 'openai',
    compression_max_tokens: 4096,
    compression_openrouter_provider: '',

    turns_before_compacting: 10,
    enable_history_compression: true,

    preferred_provider: 'openai',
    ollama_url: 'http://localhost:11434',
    minimax_url: 'https://api.minimax.chat/v1',
    custom_openai_url: '',
    custom_openai_timeout: 300,
    custom_openai_response_format: 'prompt',
    small_custom_openai_url: '',
    complex_custom_openai_url: '',
    generator_custom_openai_url: '',
    play_agent_custom_openai_url: '',
    compression_custom_openai_url: '',
  })

  t2iForm = ref({
    simple_model: '',
    simple_model_provider: 'openai',
    advanced_model: '',
    advanced_model_provider: 'openai',
    provider: 'openai',
    ollama_url: 'http://localhost:11434',
    stable_diffusion_url: 'http://127.0.0.1:7860',
    comfyui_url: 'http://127.0.0.1:8188',
    comfyui_timeout: 600,
    simple_comfyui_workflow: 'sdxl',
    advanced_comfyui_workflow: 'sdxl',
    lumigen_url: 'https://127.0.0.1:7003/mcp',
    lumigen_timeout: 300,
    lumigen_profile: '',
    lumigen_categories: [] as string[],
    simple_lumigen_profile: '',
    advanced_lumigen_profile: '',
    simple_lumigen_categories: [] as string[],
    advanced_lumigen_categories: [] as string[],
    width: null as number | null,
    height: null as number | null,
    steps: null as number | null,
    cfg_scale: null as number | null,
    simple_steps: null as number | null,
    simple_cfg_scale: null as number | null,
    advanced_steps: null as number | null,
    advanced_cfg_scale: null as number | null,
    simple_sampler_name: null as string | null,
    simple_scheduler: null as string | null,
    advanced_sampler_name: null as string | null,
    advanced_scheduler: null as string | null,
    simple_min_long_edge: null as number | null,
    advanced_min_long_edge: null as number | null,
    seed: null as number | null,
    image_format: 'webp',
    image_quality: 85,
    negative_prompt: '',
    scene_model_quality: 'advanced' as string,
    profile_model_quality: 'advanced' as string,
    protagonist_model_quality: 'advanced' as string,
    asset_model_quality: 'simple' as string,
  })

  gameForm = ref({
    whisper_model: 'tiny',
    talewyrd_enabled: true,
  })

  ttsForm = ref({
    enabled: false,
    provider: 'google',
    selected_model: 'gemini-3.8-flash-tts',
    elevenlabs_voice_id: '',
    custom_openai_url: '',
    custom_openai_voice: '',
    custom_openai_format: 'mp3',
    custom_openai_instructions: '',
    /** Browser speech: narrator voice name ('' = automatic) and voices for characters. */
    browser_voice: '',
    browser_character_voices: [] as string[],
    use_vocal_tags: true,
    use_streaming: false,
    auto_speak: true,
    voice_catalog: [] as Array<{ name: string; gender?: string; description?: string }>,
    selected_voice: 'Puck',
    speech_rate: 1.0,
    /** ElevenLabs voice parameters, shared by both speech slots. */
    elevenlabs_voice_settings: { ...ELEVENLABS_VOICE_DEFAULTS },
    /** Spoken character lines use the dialogue setup while this is on. */
    use_separate_dialogue: false,
    dialogue: {
      provider: 'google',
      selected_model: 'gemini-3.8-flash-tts',
      selected_voice: 'Puck',
      elevenlabs_voice_id: '',
      custom_openai_voice: '',
      custom_openai_format: 'mp3',
      custom_openai_instructions: '',
      browser_voice: '',
      browser_character_voices: [] as string[],
      use_vocal_tags: true,
      use_streaming: false,
    },
  })

  availableConstants = ref({
    llm_providers: [] as { id: string; name: string }[],
    image_providers: [] as { id: string; name: string }[],
    predefined_llm_models: {} as Record<string, string[]>,
    predefined_image_models: {} as Record<string, string[]>,
  })

  // ============ UI STATE ============
  isSubmitting = ref(false)
  statusMessage = ref<{ type: 'success' | 'error'; text: string } | null>(null)
  isHydratingSettings = ref(false)
  isLoadingOllamaModels = ref(false)
  isLoadingStableDiffusionModels = ref(false)
  isLoadingLlmModels = ref<Record<string, boolean>>({})

  isLoadingMinimaxModels = ref(false)

  // ============ FETCHING & INITIALIZATION ============

  /**
   * Fetch all settings from the backend and hydrate the local forms.
   * This includes API keys, model configurations, and available constants.
   */
  async fetchSettings() {
    try {
      this.isHydratingSettings.value = true
      const data = await api.getSettings()

      // Hydrate keys
      this.configuredKeys.value = data.keys || {}

      // Hydrate form data
      if (data.llm_settings) this.llmForm.value = { ...data.llm_settings as any }
      if (data.t2i_settings) this.t2iForm.value = { ...data.t2i_settings as any }
      if (data.game_settings) {
        this.gameForm.value = { ...this.gameForm.value, ...(data.game_settings as any) }
      }

      // Hydrate admin-managed catalogs used by the styles/tones sections.
      catalogService.hydrateCatalogs(data)

      // Hydrate TTS with special boolean handling
      if (data.tts_settings) {
        const ttsSettings = data.tts_settings as any
        this.ttsForm.value = {
          ...this.ttsForm.value,
          ...ttsSettings,
          use_vocal_tags: ttsSettings.use_vocal_tags !== false,
          auto_speak: ttsSettings.auto_speak !== false,
          use_separate_dialogue: ttsSettings.use_separate_dialogue === true,
          dialogue: { ...this.ttsForm.value.dialogue, ...(ttsSettings.dialogue ?? {}) },
          elevenlabs_voice_settings: { ...ELEVENLABS_VOICE_DEFAULTS, ...(ttsSettings.elevenlabs_voice_settings ?? {}) },
        }

        // Sync with audio service
        audioService.speechRate.value = this.ttsForm.value.speech_rate ?? 1.0
        console.info('[SettingsService] TTS settings hydrated.', {
          speech_rate: this.ttsForm.value.speech_rate,
        })
      }

      // Hydrate available constants
      if ((data as any).available_constants) {
        this.availableConstants.value = (data as any).available_constants
      }

      await this.fetchOllamaModels(this.llmForm.value.ollama_url)
      await this.fetchStableDiffusionModels(this.t2iForm.value.stable_diffusion_url)
    } catch (error) {
      console.error('[SettingsService] Failed to fetch settings:', error)
      this.statusMessage.value = {
        type: 'error',
        text: 'Failed to load configuration. Please refresh the page.',
      }
    } finally {
      this.isHydratingSettings.value = false
    }
  }

  async fetchOllamaModels(ollamaUrl?: string) {
    this.isLoadingOllamaModels.value = true
    try {
      const data = await api.getOllamaModels(ollamaUrl)
      const models = Array.isArray(data.models) ? data.models : []
      this.availableConstants.value = {
        ...this.availableConstants.value,
        predefined_llm_models: {
          ...this.availableConstants.value.predefined_llm_models,
          ollama: models,
        },
      }
      return models
    } catch (error) {
      console.error('[SettingsService] Failed to fetch Ollama models:', error)
      this.availableConstants.value = {
        ...this.availableConstants.value,
        predefined_llm_models: {
          ...this.availableConstants.value.predefined_llm_models,
          ollama: [],
        },
      }
      return []
    } finally {
      this.isLoadingOllamaModels.value = false
    }
  }

  async fetchStableDiffusionModels(sdUrl?: string) {
    this.isLoadingStableDiffusionModels.value = true
    try {
      const data = await api.getStableDiffusionModels(sdUrl)
      const models = Array.isArray(data.models) ? data.models : []
      this.availableConstants.value = {
        ...this.availableConstants.value,
        predefined_image_models: {
          ...this.availableConstants.value.predefined_image_models,
          stable_diffusion: models,
        },
      }
      return models
    } catch (error) {
      console.error('[SettingsService] Failed to fetch Stable Diffusion models:', error)
      this.availableConstants.value = {
        ...this.availableConstants.value,
        predefined_image_models: {
          ...this.availableConstants.value.predefined_image_models,
          stable_diffusion: ['default'],
        },
      }
      return ['default']
    } finally {
      this.isLoadingStableDiffusionModels.value = false
    }
  }

  async fetchLlmModels(provider: string, apiBase?: string) {
    this.isLoadingLlmModels.value = { ...this.isLoadingLlmModels.value, [provider]: true }
    try {
      const data = await api.getLlmModels(provider, apiBase)
      const models = Array.isArray(data.models) ? data.models : []
      if (models.length > 0 || provider === 'custom_openai') {
        this.availableConstants.value = {
          ...this.availableConstants.value,
          predefined_llm_models: {
            ...this.availableConstants.value.predefined_llm_models,
            [provider]: models,
          },
        }
        return models
      }
      return this.availableConstants.value.predefined_llm_models?.[provider] || []
    } catch (error) {
      this.statusMessage.value = { type: 'error', text: error instanceof Error ? error.message : 'Model detection failed. Enter a Model ID manually.' }
      return this.availableConstants.value.predefined_llm_models?.[provider] || []
    } finally {
      this.isLoadingLlmModels.value = { ...this.isLoadingLlmModels.value, [provider]: false }
    }
  }

  async fetchMinimaxModels(minimaxUrl?: string) {
    this.isLoadingMinimaxModels.value = true
    try {
      return await this.fetchLlmModels('minimax', minimaxUrl)
    } finally {
      this.isLoadingMinimaxModels.value = false
    }
  }

  // ============ API KEY MANAGEMENT ============

  /**
   * Save an API key for a provider.
   * The key is sent securely to the backend for storage.
   */
  async saveApiKey(provider: string, apiKey: string) {
    // Special case: Ollama uses local connection, no API key needed
    if (provider === 'ollama') {
      this.statusMessage.value = { type: 'success', text: 'Ollama nutzt lokal keinen API Key.' }
      return
    }

    if (!apiKey.trim()) {
      this.statusMessage.value = { type: 'error', text: 'API Key cannot be empty.' }
      return
    }

    this.isSubmitting.value = true
    this.statusMessage.value = null

    try {
      await api.saveApiKey(provider, apiKey)
      invalidateProviderModels(provider)
      this.statusMessage.value = { type: 'success', text: `${provider} key saved securely.` }
      await this.fetchSettings()
      await refreshConfig()
    } catch (error) {
      console.error('[SettingsService] Failed to save API key:', error)
      this.statusMessage.value = { type: 'error', text: 'Failed to save key.' }
    } finally {
      this.isSubmitting.value = false
    }
  }

  /**
   * Delete an API key for a provider.
   * The caller (ProviderKeysSection) has already asked the user.
   */
  async deleteApiKey(provider: string) {
    this.isSubmitting.value = true

    try {
      await api.deleteApiKey(provider)
      invalidateProviderModels(provider)
      this.statusMessage.value = { type: 'success', text: `${provider} key removed successfully.` }
      await this.fetchSettings()
    } catch (err: any) {
      console.error('[SettingsService] Failed to delete API key:', err)
      this.statusMessage.value = { type: 'error', text: 'Delete failed: ' + err.message }
    } finally {
      this.isSubmitting.value = false
    }
  }

  // ============ SETTINGS SAVE METHODS ============

  /**
   * Save LLM (Intelligence) configuration.
   * Updates model selections, token limits, and thinking settings.
   */
  async saveLlmSettings(payload: any) {
    this.llmForm.value = { ...payload }
    this.isSubmitting.value = true
    this.statusMessage.value = null

    try {
      await api.saveLlmSettings(this.llmForm.value)
      this.statusMessage.value = { type: 'success', text: 'Intelligence preferences updated.' }
      await refreshConfig()
    } catch (error) {
      console.error('[SettingsService] Failed to save LLM settings:', error)
      this.statusMessage.value = { type: 'error', text: 'Failed to save intelligence preferences.' }
    } finally {
      this.isSubmitting.value = false
    }
  }

  /**
   * Save Text-to-Image (T2I) configuration.
   * Updates image generation models and quality settings.
   */
  async saveT2iSettings(payload: any) {
    const cleanNum = (val: any) => {
      if (val === null || val === undefined || val === '') return null
      const num = Number(val)
      return isNaN(num) ? null : num
    }

    const cleanStr = (val: any) => {
      if (val === null || val === undefined || String(val).trim() === '') return null
      return String(val).trim()
    }

    const cleanedPayload = {
      ...payload,
      width: cleanNum(payload.width),
      height: cleanNum(payload.height),
      steps: cleanNum(payload.steps),
      cfg_scale: cleanNum(payload.cfg_scale),
      simple_steps: cleanNum(payload.simple_steps),
      simple_cfg_scale: cleanNum(payload.simple_cfg_scale),
      advanced_steps: cleanNum(payload.advanced_steps),
      advanced_cfg_scale: cleanNum(payload.advanced_cfg_scale),
      simple_sampler_name: cleanStr(payload.simple_sampler_name),
      simple_scheduler: cleanStr(payload.simple_scheduler),
      advanced_sampler_name: cleanStr(payload.advanced_sampler_name),
      advanced_scheduler: cleanStr(payload.advanced_scheduler),
      simple_min_long_edge: cleanNum(payload.simple_min_long_edge),
      advanced_min_long_edge: cleanNum(payload.advanced_min_long_edge),
      seed: cleanNum(payload.seed),
      image_quality: cleanNum(payload.image_quality),
      lumigen_url: cleanStr(payload.lumigen_url),
      lumigen_timeout: cleanNum(payload.lumigen_timeout),
      lumigen_profile: cleanStr(payload.lumigen_profile) ?? '',
      lumigen_categories: Array.isArray(payload.lumigen_categories)
        ? payload.lumigen_categories.map((c: unknown) => String(c).trim()).filter(Boolean)
        : [],
      simple_lumigen_profile: cleanStr(payload.simple_lumigen_profile) ?? '',
      advanced_lumigen_profile: cleanStr(payload.advanced_lumigen_profile) ?? '',
      simple_lumigen_categories: Array.isArray(payload.simple_lumigen_categories)
        ? payload.simple_lumigen_categories.map((c: unknown) => String(c).trim()).filter(Boolean)
        : [],
      advanced_lumigen_categories: Array.isArray(payload.advanced_lumigen_categories)
        ? payload.advanced_lumigen_categories.map((c: unknown) => String(c).trim()).filter(Boolean)
        : [],
    }

    this.t2iForm.value = cleanedPayload
    this.isSubmitting.value = true
    this.statusMessage.value = null

    try {
      await api.saveT2iSettings(this.t2iForm.value)
      this.statusMessage.value = { type: 'success', text: 'Visual preferences updated.' }
      await refreshConfig()
    } catch (error) {
      console.error('[SettingsService] Failed to save T2I settings:', error)
      this.statusMessage.value = { type: 'error', text: 'Failed to save visual preferences.' }
    } finally {
      this.isSubmitting.value = false
    }
  }

  /**
   * Save Text-to-Speech (TTS) configuration.
   * Updates voice provider, speech rate, and text chunking settings.
   * Also syncs these settings with the global audio service.
   */
  async saveTTSSettings(payload: any) {
    this.ttsForm.value = { ...payload }
    this.isSubmitting.value = true
    this.statusMessage.value = null

    try {
      console.info('[SettingsService] Saving TTS Settings:', this.ttsForm.value)
      await api.saveTTSSettings(this.ttsForm.value)

      // Sync with audio service
      audioService.speechRate.value = this.ttsForm.value.speech_rate
      audioService.resetProviderCapabilities()

      this.statusMessage.value = { type: 'success', text: 'TTS settings updated.' }
      await refreshConfig()
    } catch (error) {
      console.error('[SettingsService] Failed to save TTS settings:', error)
      this.statusMessage.value = { type: 'error', text: 'Failed to update TTS settings.' }
    } finally {
      this.isSubmitting.value = false
    }
  }

  /**
   * Save game settings.
   * Updates clock format (12/24h) and date format.
   */
  async saveGameSettings(payload: any) {
    this.gameForm.value = { ...payload }
    this.isSubmitting.value = true
    this.statusMessage.value = null

    try {
      await api.saveGameSettings(this.gameForm.value)
      this.statusMessage.value = { type: 'success', text: 'Game preferences updated.' }
      await refreshConfig()
    } catch (error) {
      console.error('[SettingsService] Failed to save game settings:', error)
      this.statusMessage.value = { type: 'error', text: 'Failed to save game preferences.' }
    } finally {
      this.isSubmitting.value = false
    }
  }
}

export const settingsService = new SettingsService()
