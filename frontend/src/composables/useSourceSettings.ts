import { computed, onMounted, ref, type ComputedRef, type Ref } from 'vue'
import { useDraft } from '@/composables/useDraft'
import { useToast } from '@/composables/useToast'
import type {
  BuiltinSource,
  SourceSettings,
  SourceSettingsService,
  WithBuiltin,
} from '@/services/librarySettingsService'
import { defaultSourceError } from '@/utils/librarySources'

export interface SourceSettingsApi<T extends SourceSettings> {
  /** The edited settings; null until loaded. */
  settings: Ref<T | null>
  builtin: ComputedRef<BuiltinSource | null>
  isLoading: Ref<boolean>
  loadError: Ref<string>
  isDirty: ComputedRef<boolean>
  changedCount: ComputedRef<number>
  isSaving: Ref<boolean>
  reset: () => void
  save: () => Promise<void>
}

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err)
}

/** Loads, edits and saves the source settings of one library (adventures or cards). */
export function useSourceSettings<T extends SourceSettings>(
  service: SourceSettingsService<T>,
  editable: (response: WithBuiltin<T>) => T,
  savedText: string,
): SourceSettingsApi<T> {
  const toast = useToast()
  const response = ref(null) as Ref<WithBuiltin<T> | null>
  const loadError = ref('')
  const isLoading = ref(true)
  const builtin = computed(() => response.value?.builtin ?? null)
  const { draft, isDirty, changedCount, isSaving, reset, commit } = useDraft<T | null>(() =>
    response.value ? editable(response.value) : null,
  )

  async function load(): Promise<void> {
    isLoading.value = true
    loadError.value = ''
    try {
      response.value = await service.load()
    } catch (err) {
      loadError.value = errorMessage(err)
    } finally {
      isLoading.value = false
    }
  }

  async function save(): Promise<void> {
    const invalid = draft.value && builtin.value && defaultSourceError(draft.value, builtin.value)
    if (invalid) {
      toast.error(invalid)
      return
    }
    try {
      let updated: WithBuiltin<T> | null = null
      await commit(async (values) => {
        if (values) updated = await service.save(values)
      })
      if (updated) response.value = updated
      toast.success(savedText)
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  onMounted(() => {
    void load()
  })

  return { settings: draft, builtin, isLoading, loadError, isDirty, changedCount, isSaving, reset, save }
}
