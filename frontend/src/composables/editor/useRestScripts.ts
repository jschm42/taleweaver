/**
 * Scripts with the trigger `on_rest` for the Resting page. They live in the adventure's script
 * list and are saved at once, like on the Scripts page; what else is unsaved in the editor form
 * survives the reload.
 */
import { computed, nextTick, ref } from 'vue'
import { useEditor } from '@/composables/editor/editorContext'
import { EDITOR_ID_PREFIXES, MAX_EDITOR_ID_LENGTH, generateEditorId } from '@/utils/editor_utils'

export interface RestScript {
  id: string
  name: string
  trigger: string
  /** ID of a time skip item; empty for every rest. */
  target: string
  code: string
  priority: number
  is_active: boolean
}

export const REST_TRIGGER = 'on_rest'
const NEW_CODE = `# rest["minutes"], rest["interrupted"], rest["is_rewind"], rest["item_id"], rest["label"]
`

export function useRestScripts() {
  const editor = useEditor()
  const draft = ref<RestScript | null>(null)

  const allScripts = computed<RestScript[]>(() => {
    const raw = (editor.adventure as Record<string, any> | null)?.scripts
    return Array.isArray(raw) ? raw : []
  })
  const scripts = computed(() => allScripts.value.filter((script) => script.trigger === REST_TRIGGER))

  function create(): void {
    draft.value = {
      id: generateEditorId({
        prefix: EDITOR_ID_PREFIXES.SCRIPT,
        takenIds: allScripts.value.map((script) => String(script.id || '')),
        maxLen: MAX_EDITOR_ID_LENGTH,
      }),
      name: 'After a rest',
      trigger: REST_TRIGGER,
      target: '',
      code: NEW_CODE,
      priority: 100,
      is_active: true,
    }
  }

  function edit(script: RestScript): void {
    draft.value = { ...script, target: script.target || '', is_active: script.is_active !== false }
  }

  async function store(next: RestScript[]): Promise<void> {
    const unsaved = JSON.parse(JSON.stringify(editor.form))
    await editor.handleUpdateScripts(next)
    await nextTick()
    Object.assign(editor.form, unsaved)
  }

  async function save(): Promise<void> {
    const script = draft.value
    if (!script) return
    const known = allScripts.value.some(({ id }) => id === script.id)
    const next = known
      ? allScripts.value.map((entry) => (entry.id === script.id ? { ...entry, ...script } : entry))
      : [...allScripts.value, script]
    await store(next)
    if (allScripts.value.some(({ id, code }) => id === script.id && code === script.code)) draft.value = null
  }

  async function remove(script: RestScript): Promise<void> {
    await store(allScripts.value.filter(({ id }) => id !== script.id))
    if (draft.value?.id === script.id) draft.value = null
  }

  const cancel = (): void => {
    draft.value = null
  }

  return { scripts, draft, create, edit, save, remove, cancel }
}
