import { ref, computed, type ComputedRef, type Ref } from 'vue'
import { api, type ImportResult } from '@/composables/useApi'
import { adventureLibraryService } from '@/services/adventureLibrary'
import { withLibraryUpdates } from '@/utils/libraryUpdates'
import { notificationService } from '@/services/notificationService'
import { usePortalModals, type PortalImportWarningType } from '@/composables/usePortalModals'
import { usePortalPendingState } from '@/composables/usePortalPendingState'
import type { AdventureTemplateSummary, CatalogTile, GameSession } from '@/types'

type ImportKind = 'adv' | 'adz'
type PendingCard = { adventureId: string; title: string; status: string; hasError: boolean; kind: 'creation' | 'import' }

export interface UsePortalDataResult {
  templates: Ref<AdventureTemplateSummary[]>
  sessions: Ref<GameSession[]>
  isLoading: Ref<boolean>
  showDeleteConfirm: Ref<boolean>
  templateToDelete: Ref<{ id: string; title: string } | null>
  showDeleteSessionConfirm: Ref<boolean>
  sessionToDelete: Ref<{ id: string; title: string } | null>
  isImporting: Ref<boolean>
  errorMsg: Ref<string>
  isSeeding: Ref<boolean>
  isDeleting: Ref<boolean>
  isDeletingSession: Ref<boolean>
  isStartingSession: Ref<boolean>
  startingSessionTemplateId: Ref<string | null>
  startingSessionTitle: Ref<string>
  showImportWarning: Ref<boolean>
  importWarningType: Ref<PortalImportWarningType>
  importConflicts: Ref<Array<{ title: string; already_exists: boolean }>>
  importInput: Ref<HTMLInputElement | null>
  importAccept: Ref<string>
  loadingWordIndex: Ref<number>
  pendingCards: ComputedRef<PendingCard[]>
  visibleTemplates: ComputedRef<AdventureTemplateSummary[]>
  updatingTemplateIds: Ref<Set<string>>
  migratingTemplateIds: Ref<Set<string>>
  isUpdatingAll: Ref<boolean>
  availableUpdatesCount: ComputedRef<number>
  updateAdventure: (templateId: string) => Promise<void>
  migrateAdventure: (templateId: string) => Promise<void>
  updateAllAdventures: () => Promise<void>
  fetchPortalData: () => Promise<void>
  startSessionForTemplate: (
    templateId: string,
    onStarted: (gameId: string) => void | Promise<void>,
    heroId?: string | null,
    redrawPortrait?: boolean,
  ) => Promise<void>
  confirmDeleteSession: (gameId: string, title: string) => void
  executeDeleteSession: () => Promise<void>
  executeDeleteAllSessions: () => Promise<void>
  copySession: (gameId: string) => Promise<void>
  duplicateAdventure: (templateId: string) => Promise<void>
  confirmDeleteTemplate: (templateId: string, title: string) => void
  executeDeleteTemplate: () => Promise<void>
  executeDeleteAllTemplates: () => Promise<void>
  closeTemplateDeleteConfirm: () => void
  closeSessionDeleteConfirm: () => void
  closeImportWarning: () => void
  executeRestoreDefaults: () => Promise<void>
  performRestoreDefaults: () => Promise<void>
  triggerImportPicker: (kindOrAccept?: 'adventure' | 'session' | string) => void
  onImportFileSelected: (event: Event) => Promise<void>
  exportAdventureAdz: (adventureId: string, title: string) => Promise<void>
  exportAdventureAdv: (adventureId: string, title: string) => Promise<void>
  removeFailedPendingCard: (adventureId: string, kind: 'creation' | 'import') => Promise<void>
  cancelAdventure: (adventureId: string) => Promise<void>
  trackNewAdventure: (adventureId: string, title: string) => void
  startLoadingWords: () => void
  stopLoadingWords: () => void
  setLoadingState: (value: boolean) => void
  showConflictModal: Ref<boolean>
  activeConflict: Ref<any>
  closeConflictModal: () => void
  confirmConflictOverwrite: () => Promise<void>
  dismissWarning: (templateId: string) => Promise<void>
  exportProgressState: Ref<{
    isOpen: boolean
    adventureTitle: string
    format: 'adz' | 'adv' | 'ads'
    progress: number
    errorMsg?: string
  }>
  cloneProgressState: Ref<{
    isOpen: boolean
    sessionTitle: string
    progress: number
    stage: 'preparing' | 'duplicating' | 'syncing' | 'completed'
    errorMsg?: string
    itemType?: 'session' | 'adventure'
  }>
  editNoteSessionId: Ref<string | null>
  editNoteValue: Ref<string>
  isSavingNote: Ref<boolean>
  openEditNote: (gameId: string, currentNote: string) => void
  saveSessionNote: (note: string) => Promise<void>
  exportSessionAds: (gameId: string, title: string) => Promise<void>
  imageStylesCatalog: Ref<CatalogTile[]>
  toneCatalog: Ref<CatalogTile[]>
}

function formatToneLabel(value?: unknown): string {
  if (!value) return ''
  let text = ''

  if (typeof value === 'object' && value !== null) {
    const objectValue = value as Record<string, unknown>
    text = String(objectValue.name || objectValue.id || '')
  } else {
    text = String(value)
    if (text.startsWith('{')) {
      try {
        const objectValue = JSON.parse(text) as Record<string, unknown>
        text = String(objectValue.name || objectValue.id || text)
      } catch {
        // Value is not parseable JSON, keep raw string.
      }
    }
  }

  const normalized = text
    .replace(/[_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()

  if (!normalized) return ''
  return normalized.replace(/\b\w/g, (ch: string) => ch.toUpperCase())
}

function makeSafeFilename(title: string, ext: string) {
  const safe = (title || 'adventure').replace(/[^a-zA-Z0-9 _-]/g, '').trim().replace(/\s+/g, '_')
  return `${safe || 'adventure'}.${ext}`
}

export function usePortalData(): UsePortalDataResult {
  const templates = ref<AdventureTemplateSummary[]>([])
  const sessions = ref<GameSession[]>([])
  const isLoading = ref(true)

  const {
    showDeleteConfirm,
    templateToDelete,
    showDeleteSessionConfirm,
    sessionToDelete,
    showImportWarning,
    importWarningType,
    importConflicts,
    openTemplateDeleteConfirm,
    closeTemplateDeleteConfirm,
    openSessionDeleteConfirm,
    closeSessionDeleteConfirm,
    openImportWarning,
    closeImportWarning,
    showConflictModal,
    activeConflict,
    openConflictModal,
    closeConflictModal,
  } = usePortalModals()

  const {
    loadingWordIndex,
    pendingCards,
    visibleTemplates,
    addPendingImportCard,
    updatePendingImportStatus,
    removePendingImportCard,
    syncPendingFromTemplates,
    removeFailedPendingCard,
    cancelAdventure,
    trackNewAdventure: trackPendingNewAdventure,
    startLoadingWords,
    stopLoadingWords,
  } = usePortalPendingState(templates, sessions)

  const isImporting = ref(false)
  const errorMsg = ref('')
  const exportProgressState = ref<{
    isOpen: boolean
    adventureTitle: string
    format: 'adz' | 'adv' | 'ads'
    progress: number
    errorMsg?: string
  }>({
    isOpen: false,
    adventureTitle: '',
    format: 'adz',
    progress: 0,
    errorMsg: undefined,
  })
  const cloneProgressState = ref<{
    isOpen: boolean
    sessionTitle: string
    progress: number
    stage: 'preparing' | 'duplicating' | 'syncing' | 'completed'
    errorMsg?: string
    itemType?: 'session' | 'adventure'
  }>({
    isOpen: false,
    sessionTitle: '',
    progress: 0,
    stage: 'preparing',
    itemType: 'session',
    errorMsg: undefined,
  })
  const isSeeding = ref(false)
  const isDeleting = ref(false)
  const isDeletingSession = ref(false)
  const isStartingSession = ref(false)
  const startingSessionTemplateId = ref<string | null>(null)
  const startingSessionTitle = ref('')
  const updatingTemplateIds = ref<Set<string>>(new Set())
  const migratingTemplateIds = ref<Set<string>>(new Set())
  const isUpdatingAll = ref(false)
  const availableUpdatesCount = computed(() => {
    return templates.value.filter((t) => !!t.has_update).length
  })

  const importInput = ref<HTMLInputElement | null>(null)
  const importAccept = ref<string>('.adv,.adz')
  const imageStylesCatalog = ref<CatalogTile[]>([])
  const toneCatalog = ref<CatalogTile[]>([])

  // Only the newest check may apply its result; an older one would describe stale templates.
  let libraryUpdatesRequest = 0

  /**
   * Marks templates with a newer version in the adventure library, in the background.
   * The portal never waits for the remote repository; failures leave the cards unchanged.
   */
  async function applyLibraryUpdates() {
    const requestId = ++libraryUpdatesRequest
    try {
      const { updates } = await adventureLibraryService.fetchUpdates()
      if (requestId === libraryUpdatesRequest) {
        templates.value = withLibraryUpdates(templates.value, updates)
      }
    } catch (err) {
      console.debug('[Portal] Library update check failed', err)
    }
  }

  /** Loads templates and sessions and synchronizes pending generation state. */
  async function fetchPortalData() {
    try {
      let fetchedTemplates: AdventureTemplateSummary[]
      let fetchedSessions: GameSession[]
      try {
        ;[fetchedTemplates, fetchedSessions] = await Promise.all([
          api.listAdventureTemplates(),
          api.listSessions(),
        ])
      } catch {
        // Single automatic retry after a brief delay to handle transient backend unavailability
        // (e.g., the backend is briefly busy right after starting a generation task).
        await new Promise<void>((resolve) => setTimeout(resolve, 1500))
        ;[fetchedTemplates, fetchedSessions] = await Promise.all([
          api.listAdventureTemplates(),
          api.listSessions(),
        ])
      }

      templates.value = Array.isArray(fetchedTemplates)
        ? fetchedTemplates.map((entry) => ({
            ...entry,
            selected_tone: formatToneLabel(entry.selected_tone),
          }))
        : []
      void applyLibraryUpdates()
      sessions.value = Array.isArray(fetchedSessions)
        ? fetchedSessions.map((entry) => ({
            ...entry,
            selected_tone: formatToneLabel(entry.selected_tone),
          }))
        : []

      try {
        const settings = await api.getSettings()
        if (settings) {
          imageStylesCatalog.value = settings.image_styles_catalog || []
          toneCatalog.value = settings.tone_catalog || []
        }
      } catch {
        // non-blocking
      }

      await syncPendingFromTemplates(fetchPortalData)
      void checkLibraryUpdates()
    } catch (error) {
      console.error('API Error:', error)
    } finally {
      isLoading.value = false
    }
  }

  /**
   * Loads the Adventure Library index once per page load (in the background) so imported
   * adventures get an update badge when the library has a newer version. The template list
   * itself only reads the cached index, so it is reloaded when the check found something new.
   */
  let libraryChecked = false
  async function checkLibraryUpdates() {
    if (libraryChecked) return
    libraryChecked = true
    try {
      const catalog = await adventureLibraryService.fetchCatalog()
      const flagged = new Set(
        templates.value.filter((t) => t.has_update && t.update_source === 'library').map((t) => t.origin_id),
      )
      const hasNewUpdate = catalog.items.some((item) => item.update_available && !flagged.has(item.entry.id))
      if (hasNewUpdate) {
        await fetchPortalData()
      }
    } catch {
      // Best effort: without the library the badges only reflect local /adventures files.
    }
  }

  /** Updates an individual adventure template from /adventures or the Adventure Library. */
  async function updateAdventure(templateId: string) {
    if (updatingTemplateIds.value.has(templateId)) return
    updatingTemplateIds.value.add(templateId)
    try {
      const res = await api.upgradeAdventureTemplate(templateId)
      notificationService.success(res.message || 'Adventure updated successfully.')
      await fetchPortalData()
    } catch (err: any) {
      console.error('Failed to update adventure:', err)
      notificationService.error(err?.message || 'Failed to update adventure.')
    } finally {
      updatingTemplateIds.value.delete(templateId)
    }
  }

  /** Migrates an individual legacy adventure template to the current format with Sequence 1. */
  async function migrateAdventure(templateId: string) {
    if (migratingTemplateIds.value.has(templateId)) return
    migratingTemplateIds.value.add(templateId)
    try {
      const res = await api.migrateAdventureTemplate(templateId)
      notificationService.success(res.message || 'Adventure format migrated successfully.')
      await fetchPortalData()
    } catch (err: any) {
      console.error('Failed to migrate adventure:', err)
      notificationService.error(err?.message || 'Failed to migrate adventure format.')
    } finally {
      migratingTemplateIds.value.delete(templateId)
    }
  }

  /** Updates all adventure templates that have newer versions in /adventures or the Adventure Library. */
  async function updateAllAdventures() {
    if (isUpdatingAll.value) return
    isUpdatingAll.value = true
    try {
      const res = await api.updateAllAdventureTemplates()
      if (res.updated_count > 0) {
        notificationService.success(`Successfully updated ${res.updated_count} adventure(s).`)
      } else {
        notificationService.info('All adventures are already up to date.')
      }
      if (res.errors && res.errors.length > 0) {
        notificationService.error(`Some updates failed: ${res.errors.join(', ')}`)
      }
      await fetchPortalData()
    } catch (err: any) {
      console.error('Failed to update all adventures:', err)
      notificationService.error(err?.message || 'Failed to update all adventures.')
    } finally {
      isUpdatingAll.value = false
    }
  }

  /** Opens delete confirmation for a specific game session. */
  function confirmDeleteSession(gameId: string, title: string) {
    openSessionDeleteConfirm(gameId, title)
  }

  /** Executes deletion for the currently selected game session. */
  async function executeDeleteSession() {
    if (!sessionToDelete.value) return

    isDeletingSession.value = true
    try {
      await api.deleteSession(sessionToDelete.value.id)
      sessions.value = sessions.value.filter((entry) => entry.game_id !== sessionToDelete.value?.id)
      closeSessionDeleteConfirm()
    } catch (error: any) {
      errorMsg.value = error?.message || 'Session could not be deleted.'
    } finally {
      isDeletingSession.value = false
    }
  }

  /** Deletes all currently listed game sessions. */
  async function executeDeleteAllSessions() {
    if (sessions.value.length === 0) return

    isDeletingSession.value = true
    try {
      const ids = sessions.value.map((entry) => entry.game_id)
      for (const gameId of ids) {
        await api.deleteSession(gameId)
      }
      await fetchPortalData()
    } catch (error: any) {
      errorMsg.value = error?.message || 'Sessions could not be deleted.'
    } finally {
      isDeletingSession.value = false
    }
  }

  /** Duplicates an existing game session. */
  async function copySession(gameId: string) {
    const sourceSession = sessions.value.find((entry) => entry.game_id === gameId)
    cloneProgressState.value = {
      isOpen: true,
      sessionTitle: sourceSession?.adventure_title || 'Session',
      progress: 8,
      stage: 'preparing',
      errorMsg: undefined,
    }

    isLoading.value = true
    try {
      cloneProgressState.value = {
        ...cloneProgressState.value,
        progress: 42,
        stage: 'duplicating',
      }
      await api.copySession(gameId)

      cloneProgressState.value = {
        ...cloneProgressState.value,
        progress: 78,
        stage: 'syncing',
      }
      await fetchPortalData()

      cloneProgressState.value = {
        ...cloneProgressState.value,
        progress: 100,
        stage: 'completed',
      }
    } catch (error: any) {
      errorMsg.value = error?.message || 'Session could not be copied.'
      cloneProgressState.value = {
        ...cloneProgressState.value,
        errorMsg: errorMsg.value,
      }
    } finally {
      isLoading.value = false
    }
  }

  /** Duplicates an existing adventure template blueprint and assets. */
  async function duplicateAdventure(templateId: string) {
    const sourceTemplate = templates.value.find((entry) => entry.template_id === templateId)
    cloneProgressState.value = {
      isOpen: true,
      sessionTitle: sourceTemplate?.title || 'Adventure',
      progress: 10,
      stage: 'preparing',
      itemType: 'adventure',
      errorMsg: undefined,
    }

    isLoading.value = true
    try {
      cloneProgressState.value = {
        ...cloneProgressState.value,
        progress: 45,
        stage: 'duplicating',
      }
      await api.duplicateAdventure(templateId)

      cloneProgressState.value = {
        ...cloneProgressState.value,
        progress: 80,
        stage: 'syncing',
      }
      await fetchPortalData()

      cloneProgressState.value = {
        ...cloneProgressState.value,
        progress: 100,
        stage: 'completed',
      }
    } catch (error: any) {
      errorMsg.value = error?.message || 'Adventure could not be duplicated.'
      cloneProgressState.value = {
        ...cloneProgressState.value,
        errorMsg: errorMsg.value,
      }
    } finally {
      isLoading.value = false
    }
  }

  /** Starts a game session from template and calls the provided continuation callback. */
  async function startSessionForTemplate(
    templateId: string,
    onStarted: (gameId: string) => void | Promise<void>,
    heroId?: string | null,
    redrawPortrait = false,
  ) {
    if (isStartingSession.value) return
    const template = templates.value.find((entry) => entry.template_id === templateId)
    isStartingSession.value = true
    startingSessionTemplateId.value = templateId
    startingSessionTitle.value = template?.title || 'Adventure'
    try {
      const result = await api.startSessionForTemplate(templateId, heroId, redrawPortrait)
      await fetchPortalData()
      await onStarted(result.game_id)
    } catch (error: any) {
      errorMsg.value = error?.message || 'Session could not be started.'
      notificationService.error(errorMsg.value)
    } finally {
      isStartingSession.value = false
      startingSessionTemplateId.value = null
      startingSessionTitle.value = ''
    }
  }

  /** Opens delete confirmation for a specific template. */
  function confirmDeleteTemplate(templateId: string, title: string) {
    openTemplateDeleteConfirm(templateId, title)
  }

  /** Executes deletion for the currently selected template. */
  async function executeDeleteTemplate() {
    if (!templateToDelete.value) return

    isDeleting.value = true
    try {
      await api.deleteAdventure(templateToDelete.value.id)
      templates.value = templates.value.filter((entry) => entry.template_id !== templateToDelete.value?.id)
      sessions.value = sessions.value.map((entry) => {
        if ((entry.template_id || entry.adventure_id) === templateToDelete.value?.id) {
          return { ...entry, template_id: null, adventure_id: null }
        }
        return entry
      })
      closeTemplateDeleteConfirm()
    } catch (error) {
      console.error('Error deleting template:', error)
    } finally {
      isDeleting.value = false
    }
  }

  /** Deletes all currently listed adventure templates. */
  async function executeDeleteAllTemplates() {
    if (templates.value.length === 0) return

    isDeleting.value = true
    try {
      const ids = templates.value.map((entry) => entry.template_id)
      for (const templateId of ids) {
        await api.deleteAdventure(templateId)
      }
      await fetchPortalData()
    } catch (error: any) {
      errorMsg.value = error?.message || 'Adventures could not be deleted.'
    } finally {
      isDeleting.value = false
    }
  }

  /** Checks import conflicts and opens warning modal when conflicts exist. */
  async function hasImportConflicts(
    type: PortalImportWarningType,
    checkFn: () => Promise<{ available_imports: Array<{ title: string; already_exists: boolean }> }>,
  ) {
    const checkRes = await checkFn()
    const conflicts = checkRes.available_imports.filter((item) => item.already_exists)

    if (conflicts.length === 0) {
      return false
    }

    openImportWarning(type, checkRes.available_imports)
    return true
  }

  /** Starts defaults restore flow with conflict pre-check. */
  async function executeRestoreDefaults() {
    try {
      const hasConflicts = await hasImportConflicts('defaults', api.checkDefaults)
      if (hasConflicts) {
        return
      }
    } catch (error) {
      console.error('Error checking for default conflicts:', error)
    }

    await performRestoreDefaults()
  }

  /** Reimports defaults and refreshes portal data. */
  async function performRestoreDefaults() {
    closeImportWarning()
    isSeeding.value = true
    try {
      await api.reimportDefaults()
      await fetchPortalData()
    } catch (error: any) {
      errorMsg.value = error?.message || 'Restoration of defaults failed.'
    } finally {
      isSeeding.value = false
    }
  }

  /** Opens hidden file picker for manual adventure or session import. */
  function triggerImportPicker(kindOrAccept?: 'adventure' | 'session' | string) {
    let accept = '.adv,.adz'
    if (kindOrAccept === 'session' || kindOrAccept === 'sessions' || kindOrAccept === '.ads') {
      accept = '.ads'
    } else if (kindOrAccept === 'adventure' || kindOrAccept === 'templates' || kindOrAccept === '.adv,.adz') {
      accept = '.adv,.adz'
    } else if (kindOrAccept) {
      accept = kindOrAccept
    }
    importAccept.value = accept
    if (importInput.value) {
      importInput.value.accept = accept
      importInput.value.click()
    }
  }

  /** An older file was converted while importing; the file itself stays old until exported. */
  function notifyConversion(result: ImportResult | undefined): void {
    if (!result?.converted_from) return
    notificationService.info(
      `Converted from format ${result.converted_from} to ${result.format_version}. ` +
        'Export the adventure to save it in the new format.',
    )
  }

  async function executeFileImport(
    file: File,
    kind: ImportKind,
    importFn: (input: File, overwrite?: boolean) => Promise<ImportResult>,
    fallbackError: string,
    overwrite: boolean = false,
  ) {
    isImporting.value = true
    const tempId = overwrite ? `overwrite-${kind}-${Date.now()}` : `${kind}-import-${Date.now()}`
    
    // Don't add a card if it's an overwrite attempt (the old card should be cleaned up or we are in a modal)
    if (!overwrite) {
      addPendingImportCard(tempId, file.name)
    }

    try {
      const result = await importFn(file, overwrite)
      notifyConversion(result)
      if (!overwrite) {
        removePendingImportCard(tempId)
      }
      await fetchPortalData()
    } catch (error: any) {
      // Check for 409 Conflict. The structured body (including
      // `conflict_info`) is attached to ApiError so we don't need to
      // re-parse a raw JSON error message.
      const status = error?.status ?? error?.response?.status
      const body = (error && typeof error === 'object' ? (error.body ?? null) : null) as
        | Record<string, unknown>
        | null
      const conflictInfo = (body && typeof body.conflict_info === 'object'
        ? (body.conflict_info as Record<string, unknown>)
        : null) as Record<string, unknown> | null

      if (status === 409 && conflictInfo) {
        openConflictModal({
          ...conflictInfo,
          file,
          kind,
        } as any)

        if (!overwrite) {
          removePendingImportCard(tempId)
        }
      } else if (status === 409) {
        // Fallback: 409 without structured conflict_info (older backend).
        // Surface as a regular import error so the user can react.
        if (!overwrite) {
          updatePendingImportStatus(
            tempId,
            error?.message || 'Adventure already exists in your library.',
            true
          )
        } else {
          errorMsg.value = error?.message || 'Overwrite failed'
        }
      } else {
        // A proxy in front of the server (nginx) rejects large uploads with an HTML page.
        const message =
          status === 413
            ? `The file is too large for the server's upload limit (client_max_body_size in nginx/nginx.conf).`
            : error?.message || fallbackError
        if (!overwrite) {
          updatePendingImportStatus(tempId, message, true)
        } else {
          errorMsg.value = status === 413 ? message : error?.message || 'Overwrite failed'
        }
      }
    } finally {
      isImporting.value = false
    }
  }

  /** Triggered by the ConflictModal when user confirms 'Replace' */
  async function confirmConflictOverwrite() {
    if (!activeConflict.value || !activeConflict.value.file) return
    
    const { file, kind } = activeConflict.value
    closeConflictModal()
    
    if (kind === 'adz') {
      await executeFileImport(file, 'adz', api.importAdz, 'ADZ overwrite failed', true)
    } else if (kind === 'adv') {
      await executeFileImport(file, 'adv', api.importAdv, 'ADV overwrite failed', true)
    }
  }

  /** Parses selected import file and routes to ADV, ADZ or ADS import handler. */
  async function onImportFileSelected(event: Event) {
    const target = event.target as HTMLInputElement
    if (!target.files || target.files.length === 0) return
    const file = target.files[0]

    const lower = file.name.toLowerCase()
    if (importAccept.value === '.ads' && !lower.endsWith('.ads')) {
      errorMsg.value = 'Only .ads session files can be imported here.'
      target.value = ''
      return
    }
    if (importAccept.value === '.adv,.adz' && !lower.endsWith('.adz') && !lower.endsWith('.adv')) {
      errorMsg.value = 'Only .adv and .adz adventure files can be imported here.'
      target.value = ''
      return
    }
    if (!lower.endsWith('.adz') && !lower.endsWith('.adv') && !lower.endsWith('.ads')) {
      errorMsg.value = 'Only .adv, .adz, and .ads are supported as import formats.'
      target.value = ''
      return
    }

    try {
      if (lower.endsWith('.adz')) {
        await executeFileImport(file, 'adz', api.importAdz, 'ADZ import failed')
      } else if (lower.endsWith('.adv')) {
        await executeFileImport(file, 'adv', api.importAdv, 'ADV import failed')
      } else if (lower.endsWith('.ads')) {
        await executeSessionImport(file)
      }
    } catch (error: any) {
      errorMsg.value = error?.message || 'Import failed.'
    } finally {
      target.value = ''
    }
  }

  async function exportAdventureFile(adventureId: string, title: string, format: ImportKind) {
    exportProgressState.value = {
      isOpen: true,
      adventureTitle: title,
      format,
      progress: 0,
      errorMsg: undefined,
    }

    let progressInterval: number | null = null

    progressInterval = window.setInterval(() => {
      if (exportProgressState.value.progress < 90) {
        const step = Math.floor(Math.random() * 5) + 3
        exportProgressState.value.progress = Math.min(90, exportProgressState.value.progress + step)
      }
    }, 150)

    try {
      const blob =
        format === 'adz'
          ? await api.downloadAdventureAdz(adventureId)
          : new Blob([JSON.stringify(await api.downloadAdventureAdv(adventureId), null, 2)], {
              type: 'application/json',
            })

      if (progressInterval) {
        clearInterval(progressInterval)
      }
      exportProgressState.value.progress = 100

      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = makeSafeFilename(title, format)
      anchor.click()
      URL.revokeObjectURL(url)
    } catch (error: any) {
      if (progressInterval) {
        clearInterval(progressInterval)
      }
      exportProgressState.value.errorMsg = error?.message || `${format.toUpperCase()} export failed`
    }
  }

  async function exportAdventureAdz(adventureId: string, title: string) {
    await exportAdventureFile(adventureId, title, 'adz')
  }

  async function exportAdventureAdv(adventureId: string, title: string) {
    await exportAdventureFile(adventureId, title, 'adv')
  }

  /** Clears the creation_error (notice) for a specific template. */
  async function dismissWarning(templateId: string) {
    try {
      await api.updateAdventureTemplate(templateId, { creation_error: null })
      // Update local state immediately to avoid re-fetch if possible, 
      // but fetchPortalData is safer for consistency.
      templates.value = templates.value.map(t => 
          t.template_id === templateId ? { ...t, creation_error: null } : t
      )
    } catch (error) {
      console.error('Error dismissing warning:', error)
    }
  }

  async function executeSessionImport(file: File) {
    isImporting.value = true
    try {
      await api.importSession(file)
      await fetchPortalData()
    } catch (error: any) {
      errorMsg.value = error?.message || 'Session import failed.'
    } finally {
      isImporting.value = false
    }
  }

  const editNoteSessionId = ref<string | null>(null)
  const editNoteValue = ref('')
  const isSavingNote = ref(false)

  function openEditNote(gameId: string, currentNote: string) {
    editNoteSessionId.value = gameId
    editNoteValue.value = currentNote
  }

  async function saveSessionNote(note: string) {
    if (!editNoteSessionId.value) return
    isSavingNote.value = true
    try {
      const updated = await api.updateSession(editNoteSessionId.value, { status_note: note })
      sessions.value = sessions.value.map((s) => {
        if (s.game_id === editNoteSessionId.value) {
          return { ...s, status_note: updated.status_note }
        }
        return s
      })
      editNoteSessionId.value = null
      editNoteValue.value = ''
    } catch (error: any) {
      errorMsg.value = error?.message || 'Failed to save note'
    } finally {
      isSavingNote.value = false
    }
  }

  async function exportSessionAds(gameId: string, title: string) {
    exportProgressState.value = {
      isOpen: true,
      adventureTitle: title,
      format: 'ads',
      progress: 0,
      errorMsg: undefined,
    }

    let progressInterval: number | null = null

    progressInterval = window.setInterval(() => {
      if (exportProgressState.value.progress < 90) {
        const step = Math.floor(Math.random() * 5) + 3
        exportProgressState.value.progress = Math.min(90, exportProgressState.value.progress + step)
      }
    }, 150)

    try {
      const blob = await api.downloadSessionAds(gameId)

      if (progressInterval) {
        clearInterval(progressInterval)
      }
      exportProgressState.value.progress = 100

      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = makeSafeFilename(title, 'ads')
      anchor.click()
      URL.revokeObjectURL(url)
    } catch (error: any) {
      if (progressInterval) {
        clearInterval(progressInterval)
      }
      exportProgressState.value.errorMsg = error?.message || 'Session export failed'
    }
  }

  /** Tracks a newly created adventure in pending state until completion. */
  function trackNewAdventure(adventureId: string, title: string) {
    trackPendingNewAdventure(adventureId, title, fetchPortalData)
  }

  function setLoadingState(value: boolean) {
    isLoading.value = value
  }

  return {
    templates,
    sessions,
    isLoading,
    showDeleteConfirm,
    templateToDelete,
    showDeleteSessionConfirm,
    sessionToDelete,
    isImporting,
    errorMsg,
    isSeeding,
    isDeleting,
    isDeletingSession,
    isStartingSession,
    startingSessionTemplateId,
    startingSessionTitle,
    showImportWarning,
    importWarningType,
    importConflicts,
    importInput,
    importAccept,
    loadingWordIndex,
    pendingCards,
    visibleTemplates,
    updatingTemplateIds,
    migratingTemplateIds,
    isUpdatingAll,
    availableUpdatesCount,
    updateAdventure,
    migrateAdventure,
    updateAllAdventures,
    fetchPortalData,
    startSessionForTemplate,
    confirmDeleteSession,
    executeDeleteSession,
    executeDeleteAllSessions,
    copySession,
    duplicateAdventure,
    confirmDeleteTemplate,
    executeDeleteTemplate,
    executeDeleteAllTemplates,
    closeTemplateDeleteConfirm,
    closeSessionDeleteConfirm,
    closeImportWarning,
    executeRestoreDefaults,
    performRestoreDefaults,
    triggerImportPicker,
    onImportFileSelected,
    exportAdventureAdz,
    exportAdventureAdv,
    removeFailedPendingCard,
    cancelAdventure,
    trackNewAdventure,
    startLoadingWords,
    stopLoadingWords,
    setLoadingState,
    showConflictModal,
    activeConflict,
    closeConflictModal,
    confirmConflictOverwrite,
    dismissWarning,
    exportProgressState,
    cloneProgressState,
    editNoteSessionId,
    editNoteValue,
    isSavingNote,
    openEditNote,
    saveSessionNote,
    exportSessionAds,
    imageStylesCatalog,
    toneCatalog,
  }
}
