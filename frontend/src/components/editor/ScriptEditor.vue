<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, watch, nextTick, computed } from 'vue'
import {
  loadCodeMirrorAndSkulpt,
  isCodeMirrorAvailable,
  validatePythonSyntaxWithSkulpt,
  runPythonWithSkulpt,
  type SyntaxCheckResult,
  type ScriptRunResult,
} from '@/utils/cdnScriptLoader'
import {
  Play,
  CheckCircle2,
  AlertCircle,
  Maximize2,
  Minimize2,
  Code2,
  HelpCircle,
  Sparkles,
  Trash2,
  Terminal,
  BookOpen,
  Search,
  Save,
  Upload,
  Download,
  Check,
  X,
} from 'lucide-vue-next'
import ScriptAiAssist from '@/components/editor/ScriptAiAssist.vue'
import ScriptNavigationTools from '@/components/editor/scripting/ScriptNavigationTools.vue'
import ScriptOutlinePanel from '@/components/editor/scripting/ScriptOutlinePanel.vue'
import ScriptSearchBar from '@/components/editor/scripting/ScriptSearchBar.vue'
import ScriptUnsavedModal from '@/components/editor/scripting/ScriptUnsavedModal.vue'
import { snippetsForContext } from '@/components/editor/scripting/scriptSnippets'
import { useScriptNavigation } from '@/components/editor/scripting/useScriptNavigation'
import { useScriptSearch } from '@/components/editor/scripting/useScriptSearch'
import { useScriptPersistence } from '@/components/editor/scripting/useScriptPersistence'
import type { CmEditor } from '@/components/editor/scripting/codeMirrorTypes'
import { triggerTwHint } from '@/utils/scriptAutocomplete'

const props = withDefaults(
  defineProps<{
    modelValue?: string
    label?: string
    helpText?: string
    context?: string
    placeholder?: string
    minHeight?: string
    maxHeight?: string
    disabled?: boolean
    showActions?: boolean
    showRunner?: boolean
    allowSave?: boolean
    allowLoad?: boolean
    allowSearch?: boolean
    filename?: string
    onSave?: (code: string) => Promise<void> | void
  }>(),
  {
    modelValue: '',
    label: '',
    helpText: '',
    context: 'general',
    placeholder: '# Enter Python script here...',
    minHeight: '130px',
    maxHeight: '450px',
    disabled: false,
    showActions: true,
    showRunner: false,
    allowSave: true,
    allowLoad: true,
    allowSearch: true,
    filename: 'script.py',
  }
)

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
  (e: 'change', value: string): void
  (e: 'save', value: string): void
  (e: 'dirty-change', isDirty: boolean): void
}>()

const editorEl = ref<HTMLDivElement | null>(null)
const fallbackTextarea = ref<HTMLTextAreaElement | null>(null)
const fileInputRef = ref<HTMLInputElement | null>(null)
const cmEditorRef = ref<CmEditor | null>(null)
const currentCode = ref(props.modelValue || '')
const isCmReady = ref(false)
const isLoadingCdn = ref(true)
const isFullscreen = ref(false)
const cursorPosition = ref({ line: 1, ch: 0 })

// Validation & Run State
const isCheckingSyntax = ref(false)
const syntaxResult = ref<SyntaxCheckResult | null>(null)
const isRunning = ref(false)
const runResult = ref<ScriptRunResult | null>(null)
const showOutputPanel = ref(false)
const showApiDocs = ref(false)

let cmInstance: any = null

watch(
  () => props.modelValue,
  (val) => {
    currentCode.value = val || ''
  }
)

function updateCode(newCode: string): void {
  currentCode.value = newCode
  emit('update:modelValue', newCode)
  emit('change', newCode)
}

const persistence = useScriptPersistence(currentCode)
watch(
  () => persistence.isDirty.value,
  (dirty) => emit('dirty-change', dirty)
)

const search = useScriptSearch(cmEditorRef, fallbackTextarea, currentCode, (newVal) => {
  if (cmInstance) {
    /* CodeMirror change event will emit */
  } else {
    updateCode(newVal)
  }
})

const navigation = useScriptNavigation(cmEditorRef, fallbackTextarea, currentCode, updateCode)
const navigationTools = ref<InstanceType<typeof ScriptNavigationTools> | null>(null)
const outlineOpen = ref(false)
watch(outlineOpen, () => nextTick(() => cmInstance?.refresh()))

// Snippet templates based on trigger context
const availableSnippets = computed(() => snippetsForContext(props.context || 'general'))

function initCodeMirror() {
  if (!editorEl.value || !isCodeMirrorAvailable()) return

  const CodeMirror = (window as any).CodeMirror

  // Destroy previous if any
  if (cmInstance) {
    const wrapper = cmInstance.getWrapperElement()
    wrapper?.parentNode?.removeChild(wrapper)
    cmInstance = null
  }

  cmInstance = CodeMirror(editorEl.value, {
    value: props.modelValue || '',
    mode: 'python',
    theme: 'material-darker',
    lineNumbers: true,
    tabSize: 4,
    indentUnit: 4,
    indentWithTabs: false,
    matchBrackets: true,
    autoCloseBrackets: true,
    viewportMargin: Infinity,
    readOnly: props.disabled,
    extraKeys: {
      Tab: (cm: any) => {
        cm.replaceSelection('    ', 'end')
      },
      'Ctrl-F': () => {
        if (props.allowSearch) search.openSearch()
      },
      'Cmd-F': () => {
        if (props.allowSearch) search.openSearch()
      },
      'Ctrl-S': () => {
        if (props.allowSave) void handleSave()
      },
      'Cmd-S': () => {
        if (props.allowSave) void handleSave()
      },
      'Cmd-Space': (cm: any) => {
        triggerTwHint(cm, true)
      },
      'Ctrl-Space': (cm: any) => {
        triggerTwHint(cm, true)
      },
    },
  })

  cmEditorRef.value = cmInstance as CmEditor

  cmInstance.on('change', () => {
    const val = cmInstance.getValue()
    if (val !== props.modelValue) {
      emit('update:modelValue', val)
      emit('change', val)
    }
  })

  cmInstance.on('inputRead', (cm: any, change: any) => {
    if (change.origin === '+delete') return
    const text = change.text && change.text[0]
    if (!text) return
    if (text === '.' || /^[a-zA-Z0-9_]$/.test(text)) {
      setTimeout(() => {
        triggerTwHint(cm, false)
      }, 20)
    }
  })

  cmInstance.on('cursorActivity', () => {
    const cur = cmInstance.getCursor()
    cursorPosition.value = { line: cur.line + 1, ch: cur.ch + 1 }
  })

  isCmReady.value = true
  setupVisibilityObservers()
  nextTick(() => {
    cmInstance?.refresh()
  })
}

let resizeObserver: ResizeObserver | null = null
let intersectionObserver: IntersectionObserver | null = null

function setupVisibilityObservers() {
  if (!editorEl.value) return

  if (typeof ResizeObserver !== 'undefined' && !resizeObserver) {
    resizeObserver = new ResizeObserver((entries) => {
      for (const entry of entries) {
        if (entry.contentRect.width > 0 && entry.contentRect.height > 0) {
          if (cmInstance) {
            cmInstance.refresh()
          }
        }
      }
    })
    resizeObserver.observe(editorEl.value)
  }

  if (typeof IntersectionObserver !== 'undefined' && !intersectionObserver) {
    intersectionObserver = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting && cmInstance) {
          cmInstance.refresh()
        }
      }
    })
    intersectionObserver.observe(editorEl.value)
  }
}

// Watch external modelValue changes
watch(
  () => props.modelValue,
  (newVal) => {
    if (cmInstance) {
      if ((newVal || '') !== cmInstance.getValue()) {
        const cur = cmInstance.getCursor()
        search.clearMarks()
        cmInstance.setValue(newVal || '')
        cmInstance.setCursor(cur)
      }
      nextTick(() => {
        cmInstance?.refresh()
      })
    }
  },
  { immediate: true }
)

watch(
  () => props.disabled,
  (val) => {
    cmInstance?.setOption('readOnly', val)
  }
)

watch(
  () => isFullscreen.value,
  () => {
    nextTick(() => {
      cmInstance?.refresh()
      setTimeout(() => {
        cmInstance?.refresh()
        if (cmInstance) cmInstance.focus()
      }, 50)
    })
  }
)

function handleFallbackInput(e: Event) {
  const target = e.target as HTMLTextAreaElement
  emit('update:modelValue', target.value)
  emit('change', target.value)
}

function insertSnippet(snippetCode: string) {
  if (cmInstance) {
    const doc = cmInstance.getDoc()
    const cursor = doc.getCursor()
    doc.replaceRange(snippetCode, cursor)
    cmInstance.focus()
  } else {
    const current = props.modelValue || ''
    const updated = current ? current + '\n' + snippetCode : snippetCode
    emit('update:modelValue', updated)
    emit('change', updated)
  }
}

function insertNamedSnippet(type: string) {
  const snippets: Record<string, string> = {
    player: 'tw.player.damage(5)\n',
    story: "tw.story.narrate('You take the piece of chocolate. Maybe it will help with the persuasion.')\n",
    system: "tw.system('System notification message.')\n",
    vars: "tw.vars.set('quest_flag', True)\n",
    scene: "tw.scene.set_attribute('visited', True)\n",
    exits: "tw.exits.unlock('EXIT_ID')\n",
    npcs: "tw.npcs.move('NPC_ID', 'SCENE_ID')\n",
    switches: "tw.switches.set_state('SWITCH_ID', 'ON')\n",
  }
  if (snippets[type]) {
    insertSnippet(snippets[type])
  }
}

/** Replaces the whole code with an accepted AI proposal; Ctrl+Z restores the previous code. */
function applyAiCode(code: string) {
  if (cmInstance) {
    const doc = cmInstance.getDoc()
    const last = doc.lastLine()
    doc.replaceRange(code, { line: 0, ch: 0 }, { line: last, ch: doc.getLine(last).length })
    cmInstance.focus()
  } else {
    emit('update:modelValue', code)
    emit('change', code)
  }
  syntaxResult.value = null
}

const isConfirmingClear = ref(false)
let clearConfirmTimer: ReturnType<typeof setTimeout> | null = null

function requestClear() {
  isConfirmingClear.value = true
  if (clearConfirmTimer) {
    clearTimeout(clearConfirmTimer)
  }
  clearConfirmTimer = setTimeout(() => {
    isConfirmingClear.value = false
    clearConfirmTimer = null
  }, 4000)
}

function cancelClear() {
  isConfirmingClear.value = false
  if (clearConfirmTimer) {
    clearTimeout(clearConfirmTimer)
    clearConfirmTimer = null
  }
}

function executeClear() {
  cancelClear()
  if (cmInstance) {
    const doc = cmInstance.getDoc()
    const last = doc.lastLine()
    doc.replaceRange('', { line: 0, ch: 0 }, { line: last, ch: doc.getLine(last).length })
    cmInstance.focus()
  } else {
    emit('update:modelValue', '')
    emit('change', '')
  }
  syntaxResult.value = null
  runResult.value = null
  showOutputPanel.value = false
}

function handleCheckSyntax() {
  isCheckingSyntax.value = true
  showOutputPanel.value = true
  runResult.value = null
  const code = cmInstance ? cmInstance.getValue() : props.modelValue || ''
  try {
    const res = validatePythonSyntaxWithSkulpt(code)
    syntaxResult.value = res
  } catch (err: any) {
    syntaxResult.value = {
      valid: false,
      error: err.message || 'Syntax parsing failed',
    }
  } finally {
    isCheckingSyntax.value = false
  }
}

async function handleRunScript() {
  isRunning.value = true
  showOutputPanel.value = true
  const code = cmInstance ? cmInstance.getValue() : props.modelValue || ''

  // Validate syntax first
  const syntaxCheck = validatePythonSyntaxWithSkulpt(code)
  syntaxResult.value = syntaxCheck

  if (!syntaxCheck.valid) {
    runResult.value = {
      success: false,
      output: '',
      error: syntaxCheck.error || 'Syntax error detected prior to run.',
    }
    isRunning.value = false
    return
  }

  try {
    const res = await runPythonWithSkulpt(code)
    runResult.value = res
  } catch (err: any) {
    runResult.value = {
      success: false,
      output: '',
      error: err.message || 'Execution error',
    }
  } finally {
    isRunning.value = false
  }
}

function toggleFullscreen() {
  isFullscreen.value = !isFullscreen.value
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && isFullscreen.value) {
    isFullscreen.value = false
  }
}

onMounted(async () => {
  window.addEventListener('keydown', handleKeydown)
  isLoadingCdn.value = true
  try {
    const { codeMirrorLoaded } = await loadCodeMirrorAndSkulpt()
    if (codeMirrorLoaded) {
      await nextTick()
      initCodeMirror()
    }
  } catch (err) {
    console.warn('[ScriptEditor] Failed to load CDN resources, falling back to textarea', err)
  } finally {
    isLoadingCdn.value = false
  }
})

onBeforeUnmount(() => {
  if (clearConfirmTimer) {
    clearTimeout(clearConfirmTimer)
    clearConfirmTimer = null
  }
  window.removeEventListener('keydown', handleKeydown)
  resizeObserver?.disconnect()
  resizeObserver = null
  intersectionObserver?.disconnect()
  intersectionObserver = null
  try {
    search.clearMarks()
  } catch { /* best-effort cleanup */ }
  cmEditorRef.value = null
  if (cmInstance) {
    try {
      const wrapper = cmInstance.getWrapperElement()
      if (wrapper && wrapper.parentNode) {
        wrapper.parentNode.removeChild(wrapper)
      }
    } catch { /* best-effort cleanup */ }
    cmInstance = null
  }
})

async function handleSave(): Promise<boolean> {
  if (props.disabled || persistence.isSaving.value) return false
  const code = cmInstance ? cmInstance.getValue() : currentCode.value
  const ok = await persistence.requestSave(code, async (c) => {
    emit('save', c)
    if (props.onSave) {
      await props.onSave(c)
    }
  })
  if (ok) {
    persistence.markSaved(code)
  }
  return ok
}

function triggerFileInput(): void {
  if (props.disabled) return
  persistence.requestLoad(() => {
    fileInputRef.value?.click()
  })
}

function onFileSelected(e: Event): void {
  const target = e.target as HTMLInputElement
  const file = target.files?.[0]
  if (!file) return
  persistence.loadScriptFromFile(file, (loaded) => {
    if (cmInstance) {
      cmInstance.setValue(loaded)
    } else {
      updateCode(loaded)
    }
    persistence.markSaved(loaded)
  })
  target.value = ''
}

function handleExport(): void {
  const code = cmInstance ? cmInstance.getValue() : currentCode.value
  persistence.exportScriptToFile(code, props.filename)
}

function handleContainerKeydown(e: KeyboardEvent): void {
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === 'i') {
    e.preventDefault()
    navigationTools.value?.openPicker()
  } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'f') {
    if (props.allowSearch) {
      e.preventDefault()
      search.openSearch()
    }
  } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    if (props.allowSave) {
      e.preventDefault()
      void handleSave()
    }
  }
}

defineExpose({
  isDirty: persistence.isDirty,
  saveScript: handleSave,
  loadScript: (code: string) => {
    persistence.requestLoad(() => {
      if (cmInstance) {
        cmInstance.setValue(code)
      } else {
        updateCode(code)
      }
      persistence.markSaved(code)
    })
  },
  openSearch: search.openSearch,
  closeSearch: search.closeSearch,
  cmInstance: () => cmInstance,
})
</script>

<template>
  <div class="script-editor-root">
    <Teleport to="body" :disabled="!isFullscreen">
      <!-- Fullscreen Backdrop -->
      <div
        v-if="isFullscreen"
        class="fixed inset-0 bg-black/80 backdrop-blur-sm z-[9998] transition-opacity"
        @click="toggleFullscreen"
      />
  <div
    :class="[
      'script-editor-container flex flex-col rounded-xl border border-white/10 bg-slate-950/90 transition-all overflow-hidden',
      isFullscreen ? 'fixed inset-4 z-[9999] shadow-2xl bg-slate-950 border-amber-500/50' : 'relative',
    ]"
    @keydown="handleContainerKeydown"
  >
    <!-- Header / Toolbar -->
    <div
      class="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2 border-b border-white/5 bg-slate-900/70 select-none"
    >
      <!-- Label & Help -->
      <div class="flex items-center gap-2 min-w-0">
        <div class="flex items-center gap-1.5">
          <Code2 class="w-3.5 h-3.5 text-amber-400 shrink-0" />
          <span
            v-if="label"
            class="text-[11px] font-black text-amber-500 uppercase tracking-widest truncate"
          >
            {{ label }}
          </span>
          <span
            class="text-[9px] font-mono px-1.5 py-0.2 rounded bg-amber-500/10 text-amber-400 border border-amber-500/20 font-bold"
          >
            PY
          </span>
        </div>

        <div v-if="helpText" class="group relative flex items-center">
          <HelpCircle class="w-3.5 h-3.5 text-slate-500 hover:text-white cursor-help transition-colors" />
          <div
            class="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 w-64 p-3 bg-slate-800 text-[10px] text-slate-300 font-normal normal-case tracking-normal rounded-xl shadow-2xl opacity-0 group-hover:opacity-100 pointer-events-none transition-opacity border border-white/10 z-50 space-y-1.5"
          >
            <div>{{ helpText }}</div>
            <div class="text-[9px] text-amber-300 font-mono border-t border-white/10 pt-1">
              📖 Guide: docs/scripting_engine.md
            </div>
          </div>
        </div>

        <!-- Cursor line/col -->
        <span
          v-if="isCmReady"
          class="hidden sm:inline-block text-[10px] font-mono text-slate-500 ml-2"
        >
          Ln {{ cursorPosition.line }}, Col {{ cursorPosition.ch }}
        </span>
      </div>

      <!-- Actions -->
      <!-- Wraps in narrow columns (dialogs, two-column forms) instead of overflowing. -->
      <div v-if="showActions" class="flex min-w-0 flex-wrap items-center justify-end gap-1.5">
        <!-- In-Editor Search Toggle -->
        <button
          v-if="allowSearch"
          type="button"
          @click="search.toggleSearch"
          :class="[
            'flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border transition-colors',
            search.isOpen.value
              ? 'bg-amber-500/20 text-amber-300 border-amber-500/40 shadow-sm'
              : 'bg-slate-800/80 hover:bg-slate-700 text-slate-300 border-white/5',
          ]"
          title="Search & Replace (Ctrl+F)"
        >
          <Search class="w-3 h-3 text-amber-400" />
          <span class="hidden md:inline">Find</span>
        </button>

        <!-- File Load -->
        <input
          ref="fileInputRef"
          type="file"
          accept=".py,.txt"
          class="hidden"
          @change="onFileSelected"
        />
        <button
          v-if="allowLoad"
          type="button"
          @click="triggerFileInput"
          :disabled="disabled || persistence.isLoading.value"
          class="flex items-center gap-1 px-2 py-1 rounded-lg bg-slate-800/80 hover:bg-slate-700 text-[11px] font-bold text-slate-300 transition-colors border border-white/5 disabled:opacity-40"
          title="Load script from file"
        >
          <Upload class="w-3 h-3 text-sky-400" />
          <span class="hidden md:inline">{{ persistence.isLoading.value ? 'Loading...' : 'Load' }}</span>
        </button>

        <!-- Export / Download -->
        <button
          type="button"
          @click="handleExport"
          :disabled="!modelValue"
          class="flex items-center gap-1 px-2 py-1 rounded-lg bg-slate-800/80 hover:bg-slate-700 text-[11px] font-bold text-slate-300 transition-colors border border-white/5 disabled:opacity-40"
          title="Export script to .py file"
        >
          <Download class="w-3 h-3 text-indigo-400" />
          <span class="hidden md:inline">Export</span>
        </button>

        <!-- Save Script -->
        <button
          v-if="allowSave"
          type="button"
          @click="handleSave"
          :disabled="disabled || persistence.isSaving.value"
          :class="[
            'relative flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-bold border transition-all disabled:opacity-40',
            persistence.isDirty.value
              ? 'bg-amber-600/80 hover:bg-amber-500 text-white border-amber-500/50 shadow-sm'
              : 'bg-slate-800/80 hover:bg-slate-700 text-slate-300 border-white/5',
          ]"
          title="Save script (Ctrl+S)"
        >
          <Save v-if="!persistence.saveSuccess.value" class="w-3.5 h-3.5" :class="persistence.isDirty.value ? 'text-white' : 'text-amber-400'" />
          <Check v-else class="w-3.5 h-3.5 text-emerald-300" />
          <span class="hidden sm:inline">
            {{ persistence.isSaving.value ? 'Saving...' : persistence.saveSuccess.value ? 'Saved' : 'Save' }}
          </span>
          <span
            v-if="persistence.isDirty.value"
            class="w-1.5 h-1.5 rounded-full bg-amber-300 animate-pulse"
            title="Unsaved changes"
          ></span>
        </button>

        <!-- Scripting Engine Docs (?) Button -->
        <button
          type="button"
          @click="showApiDocs = !showApiDocs"
          :class="[
            'flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border transition-colors',
            showApiDocs
              ? 'bg-amber-500/20 text-amber-300 border-amber-500/40 shadow-sm'
              : 'bg-slate-800/80 hover:bg-slate-700 text-slate-300 border-white/5',
          ]"
          title="TaleWeaver Scripting Guide & Reference (docs/scripting_engine.md)"
        >
          <BookOpen class="w-3 h-3 text-amber-400" />
          <span class="hidden md:inline">Docs</span>
          <span class="text-amber-400 font-black">?</span>
        </button>

        <!-- Snippets Dropdown -->
        <div class="relative group">
          <button
            type="button"
            class="flex items-center gap-1 px-2 py-1 rounded-lg bg-slate-800/80 hover:bg-slate-700 text-[11px] font-bold text-slate-300 transition-colors border border-white/5"
            title="Insert Code Snippet"
          >
            <Sparkles class="w-3 h-3 text-amber-400" />
            <span class="hidden md:inline">Snippets</span>
          </button>
          <div
            class="absolute right-0 top-full mt-1 w-56 p-1.5 bg-slate-900 border border-white/10 rounded-xl shadow-2xl opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all z-50 space-y-1"
          >
            <button
              v-for="(snip, idx) in availableSnippets"
              :key="idx"
              type="button"
              @click="insertSnippet(snip.code)"
              class="w-full text-left px-2.5 py-1.5 text-xs text-slate-300 hover:bg-amber-500/10 hover:text-amber-300 rounded-lg transition-colors truncate block"
            >
              {{ snip.label }}
            </button>
          </div>
        </div>

        <ScriptNavigationTools
          ref="navigationTools"
          v-model:outline-open="outlineOpen"
          :function-count="navigation.functions.value.length"
          :disabled="disabled"
          @insert-id="navigation.insertId"
        />

        <!-- AI Optimize / AI Generate (diff preview before anything changes) -->
        <ScriptAiAssist
          :code="modelValue || ''"
          :context="context"
          :label="label"
          :disabled="disabled"
          @apply="applyAiCode"
        />

        <!-- Syntax Check (Skulpt) -->
        <button
          type="button"
          @click="handleCheckSyntax"
          :disabled="isCheckingSyntax || !modelValue"
          class="flex items-center gap-1.5 px-3 py-1 rounded-lg bg-emerald-600/80 hover:bg-emerald-500 text-white text-[11px] font-bold transition-all disabled:opacity-40 shadow-sm"
          title="Verify Python syntax in-browser using Skulpt AST"
        >
          <CheckCircle2 class="w-3.5 h-3.5" />
          <span>{{ isCheckingSyntax ? 'Checking...' : 'Check Syntax' }}</span>
        </button>

        <!-- Optional Test Run (only if explicitly enabled) -->
        <button
          v-if="showRunner"
          type="button"
          @click="handleRunScript"
          :disabled="isRunning || !modelValue"
          class="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 text-[11px] font-bold transition-all disabled:opacity-40"
          title="Simulate script in browser sandbox"
        >
          <Play class="w-3 h-3 text-emerald-400" />
          <span class="hidden sm:inline">{{ isRunning ? 'Running...' : 'Run' }}</span>
        </button>

        <!-- Clear / Clear Confirmation -->
        <div
          v-if="modelValue && isConfirmingClear"
          class="flex items-center gap-1 bg-rose-500/15 border border-rose-500/40 rounded-lg px-2 py-0.5 text-[11px] animate-fadeIn"
        >
          <span class="text-rose-300 font-medium select-none">Clear all?</span>
          <button
            type="button"
            @click="executeClear"
            class="flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-rose-600 hover:bg-rose-500 text-white font-bold transition-colors"
            title="Confirm clear"
          >
            <Check class="w-3 h-3" />
            <span>Clear</span>
          </button>
          <button
            type="button"
            @click="cancelClear"
            class="p-0.5 rounded text-slate-400 hover:text-white transition-colors"
            title="Cancel"
          >
            <X class="w-3 h-3" />
          </button>
        </div>
        <button
          v-else-if="modelValue"
          type="button"
          @click="requestClear"
          class="p-1 rounded-lg text-slate-500 hover:text-rose-400 hover:bg-rose-500/10 transition-colors"
          title="Clear code"
        >
          <Trash2 class="w-3.5 h-3.5" />
        </button>

        <!-- Visual divider between editor actions and window controls -->
        <div class="h-3.5 w-px bg-white/10 mx-0.5" aria-hidden="true"></div>

        <!-- Fullscreen Toggle -->
        <button
          type="button"
          @click="toggleFullscreen"
          class="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-white/5 transition-colors"
          :title="isFullscreen ? 'Exit Fullscreen' : 'Expand Fullscreen'"
        >
          <Minimize2 v-if="isFullscreen" class="w-3.5 h-3.5 text-amber-400" />
          <Maximize2 v-else class="w-3.5 h-3.5" />
        </button>
      </div>
    </div>

    <!-- Persistence Error Notice -->
    <div
      v-if="persistence.saveError.value || persistence.loadError.value"
      class="px-3.5 py-2 bg-rose-500/10 border-b border-rose-500/20 text-rose-300 text-xs flex items-center justify-between"
    >
      <div class="flex items-center gap-2">
        <AlertCircle class="w-4 h-4 text-rose-400 shrink-0" />
        <span>{{ persistence.saveError.value || persistence.loadError.value }}</span>
      </div>
      <button
        type="button"
        class="text-rose-400 hover:text-rose-200 text-xs font-bold px-1.5 py-0.5 rounded hover:bg-white/5"
        @click="persistence.saveError.value = null; persistence.loadError.value = null"
      >
        ✕
      </button>
    </div>

    <!-- Scripting Guide / API Reference Drawer -->
    <div
      v-if="showApiDocs"
      class="border-b border-white/10 bg-slate-900/95 p-3.5 text-xs space-y-2.5 max-h-72 overflow-y-auto"
    >
      <div class="flex items-center justify-between pb-1.5 border-b border-white/10">
        <div class="flex items-center gap-2">
          <BookOpen class="w-3.5 h-3.5 text-amber-400" />
          <span class="font-bold text-white uppercase tracking-wider text-[11px]">
            TaleWeaver Scripting Guide & Reference
          </span>
          <span class="text-[9px] font-mono text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded border border-emerald-500/20">
            docs/scripting_engine.md
          </span>
        </div>
        <button
          type="button"
          @click="showApiDocs = false"
          class="text-slate-400 hover:text-white text-xs font-bold px-1.5 py-0.5 rounded hover:bg-white/5"
        >
          ✕
        </button>
      </div>

      <p class="text-[11px] text-slate-300 leading-relaxed font-sans">
        Event-driven Python logic executed in a sandboxed turn loop. Full documentation, examples, and safety rules are in
        <code class="text-amber-300 font-mono bg-black/40 px-1.5 py-0.5 rounded border border-white/5">docs/scripting_engine.md</code>
      </p>

      <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2 text-[11px] font-mono">
        <div class="p-2 bg-slate-950/70 border border-white/5 rounded-lg space-y-1">
          <div class="flex items-center justify-between">
            <span class="font-bold text-emerald-400">tw.player</span>
            <button type="button" @click="insertNamedSnippet('player')" class="text-[10px] text-slate-500 hover:text-amber-300 font-sans">Insert</button>
          </div>
          <p class="text-[10px] text-slate-400 font-sans">
            <code>.has_item(id)</code>, <code>.damage(n)</code>, <code>.heal(n)</code>, <code>.set_stat(k, v)</code>
          </p>
        </div>

        <div class="p-2 bg-slate-950/70 border border-white/5 rounded-lg space-y-1">
          <div class="flex items-center justify-between">
            <span class="font-bold text-emerald-400">tw.story</span>
            <button type="button" @click="insertNamedSnippet('story')" class="text-[10px] text-slate-500 hover:text-amber-300 font-sans">Insert</button>
          </div>
          <p class="text-[10px] text-slate-400 font-sans">
            <code>.narrate(text)</code> (GM Narration), <code>.narrate_raw(text)</code> (verbatim GM text), <code>.direct(text)</code> (soft hint for the GM's next narration), <code>.system(text)</code> (System Note)
          </p>
        </div>

        <div class="p-2 bg-slate-950/70 border border-white/5 rounded-lg space-y-1">
          <div class="flex items-center justify-between">
            <span class="font-bold text-emerald-400">tw.vars</span>
            <button type="button" @click="insertNamedSnippet('vars')" class="text-[10px] text-slate-500 hover:text-amber-300 font-sans">Insert</button>
          </div>
          <p class="text-[10px] text-slate-400 font-sans">
            <code>.get(k, default)</code>, <code>.set(k, v)</code> (persists across turns)
          </p>
        </div>

        <div class="p-2 bg-slate-950/70 border border-white/5 rounded-lg space-y-1">
          <div class="flex items-center justify-between">
            <span class="font-bold text-emerald-400">tw.scene</span>
            <button type="button" @click="insertNamedSnippet('scene')" class="text-[10px] text-slate-500 hover:text-amber-300 font-sans">Insert</button>
          </div>
          <p class="text-[10px] text-slate-400 font-sans">
            <code>.id</code>, <code>.name</code>, <code>.get_attribute(k)</code>, <code>.set_attribute(k, v)</code>
          </p>
        </div>

        <div class="p-2 bg-slate-950/70 border border-white/5 rounded-lg space-y-1">
          <div class="flex items-center justify-between">
            <span class="font-bold text-emerald-400">tw.exits</span>
            <button type="button" @click="insertNamedSnippet('exits')" class="text-[10px] text-slate-500 hover:text-amber-300 font-sans">Insert</button>
          </div>
          <p class="text-[10px] text-slate-400 font-sans">
            <code>.unlock(id)</code>, <code>.lock(id, reason)</code>, <code>.reveal(id)</code>
          </p>
        </div>

        <div class="p-2 bg-slate-950/70 border border-white/5 rounded-lg space-y-1">
          <div class="flex items-center justify-between">
            <span class="font-bold text-emerald-400">tw.npcs</span>
            <button type="button" @click="insertNamedSnippet('npcs')" class="text-[10px] text-slate-500 hover:text-amber-300 font-sans">Insert</button>
          </div>
          <p class="text-[10px] text-slate-400 font-sans">
            <code>.get(id)</code>, <code>.say(id, text)</code>, <code>.say_directed(id, direction)</code>, <code>.consume(id, item_id)</code>, <code>.move(id, target_scene)</code>, <code>.set_character(id, text)</code>, <code>.add_trait(id, t)</code>
          </p>
        </div>

        <div class="p-2 bg-slate-950/70 border border-white/5 rounded-lg space-y-1">
          <div class="flex items-center justify-between">
            <span class="font-bold text-emerald-400">tw.switches</span>
            <button type="button" @click="insertNamedSnippet('switches')" class="text-[10px] text-slate-500 hover:text-amber-300 font-sans">Insert</button>
          </div>
          <p class="text-[10px] text-slate-400 font-sans">
            <code>.get_state(id)</code>, <code>.set_state(id, s)</code>, <code>.flip(id)</code>, <code>.is_state(id, s)</code>
          </p>
        </div>
      </div>
    </div>

    <!-- Main Editor Canvas -->
    <div class="flex min-h-0 flex-1">
    <div
      class="relative min-w-0 flex-1 min-h-0 bg-slate-950 font-mono text-xs overflow-hidden"
      :style="{
        '--cm-min-height': isFullscreen ? '400px' : minHeight,
        '--cm-max-height': isFullscreen ? 'none' : maxHeight,
        minHeight: isFullscreen ? '400px' : minHeight,
      }"
    >
      <!-- Loading CDN Spinner / Notice -->
      <div
        v-if="isLoadingCdn && !isCmReady"
        class="absolute inset-0 flex items-center justify-center bg-slate-950/80 z-10 backdrop-blur-sm gap-2 text-slate-400 text-xs"
      >
        <div class="w-3.5 h-3.5 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin"></div>
        <span>Loading Python Editor engine...</span>
      </div>

      <!-- CodeMirror Container -->
      <div
        ref="editorEl"
        v-show="isCmReady"
        :class="['codemirror-wrapper w-full h-full text-slate-200', { 'codemirror-fill': isFullscreen }]"
      ></div>

      <!-- Fallback Textarea if CDN is offline or unavailable -->
      <textarea
        v-if="!isCmReady"
        ref="fallbackTextarea"
        :value="modelValue"
        @input="handleFallbackInput"
        :placeholder="placeholder"
        :disabled="disabled"
        rows="5"
        class="w-full h-full p-3 bg-transparent text-emerald-300 font-mono text-xs focus:outline-none resize-y leading-relaxed"
        spellcheck="false"
      ></textarea>

      <!-- Search & Replace Bar -->
      <ScriptSearchBar
        v-if="search.isOpen.value"
        v-model:query="search.query.value"
        v-model:replace-text="search.replaceText.value"
        v-model:match-case="search.matchCase.value"
        v-model:whole-word="search.wholeWord.value"
        v-model:use-regex="search.useRegex.value"
        :current-match-index="search.currentMatchIndex.value"
        :total-matches="search.totalMatches.value"
        :limit-reached="search.limitReached.value"
        :error="search.searchError.value"
        :can-replace="!disabled"
        @next="search.findNext"
        @prev="search.findPrev"
        @replace="search.replaceCurrent"
        @replace-all="search.replaceAll"
        @close="search.closeSearch"
      />
    </div>
    <ScriptOutlinePanel
      v-if="outlineOpen"
      :functions="navigation.functions.value"
      :cursor-line="cursorPosition.line"
      @select="navigation.jumpTo"
      @close="outlineOpen = false"
    />
    </div>

    <!-- Output / Results Drawer -->
    <div
      v-if="showOutputPanel && (syntaxResult || runResult)"
      class="border-t border-white/10 bg-slate-900/95 p-3 text-xs font-mono space-y-2 max-h-48 overflow-y-auto"
    >
      <div class="flex items-center justify-between">
        <span class="flex items-center gap-1.5 font-bold uppercase tracking-wider text-[10px] text-slate-400">
          <Terminal class="w-3 h-3 text-amber-400" />
          Syntax Validation Output
        </span>
        <button
          type="button"
          @click="showOutputPanel = false"
          class="text-slate-500 hover:text-white text-[10px]"
        >
          Close [x]
        </button>
      </div>

      <!-- Syntax Check Feedback -->
      <div
        v-if="syntaxResult"
        :class="[
          'p-2 rounded-lg border flex items-start gap-2',
          syntaxResult.valid
            ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
            : 'bg-rose-500/10 border-rose-500/30 text-rose-300',
        ]"
      >
        <CheckCircle2 v-if="syntaxResult.valid" class="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
        <AlertCircle v-else class="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
        <div class="text-[11px] leading-tight">
          <span class="font-bold">
            {{ syntaxResult.valid ? 'Python 3 Syntax Validated (Skulpt AST)' : 'Syntax Error' }}
          </span>
          <p v-if="!syntaxResult.valid" class="text-rose-200 mt-1 whitespace-pre-wrap font-mono">
            {{ syntaxResult.error }}
          </p>
        </div>
      </div>

      <!-- Run Result Feedback -->
      <div
        v-if="runResult"
        :class="[
          'p-2 rounded-lg border',
          runResult.success
            ? 'bg-slate-950/80 border-emerald-500/20 text-emerald-200'
            : 'bg-rose-500/10 border-rose-500/30 text-rose-300',
        ]"
      >
        <div class="flex items-center justify-between pb-1 mb-1 border-b border-white/5 text-[10px]">
          <span :class="runResult.success ? 'text-emerald-400 font-bold' : 'text-rose-400 font-bold'">
            {{ runResult.success ? '✓ Run Simulation Success' : '✕ Simulation Failed' }}
          </span>
        </div>
        <pre class="text-[11px] font-mono text-slate-300 whitespace-pre-wrap leading-relaxed max-h-32 overflow-y-auto">{{ runResult.output }}</pre>
        <p v-if="runResult.error" class="text-rose-400 mt-1 font-bold whitespace-pre-wrap">
          {{ runResult.error }}
        </p>
      </div>
    </div>
  </div>
    </Teleport>

    <ScriptUnsavedModal
      v-if="persistence.showUnsavedModal.value"
      @cancel="persistence.cancelLoad"
      @confirm="persistence.confirmDiscardAndLoad"
    />
  </div>
</template>

<style>
.codemirror-wrapper {
  overflow: hidden;
  height: 100%;
}

.cm-search-match {
  background-color: rgba(234, 179, 8, 0.35) !important;
  border-bottom: 1px solid rgba(234, 179, 8, 0.8) !important;
  border-radius: 2px;
}

.cm-search-match-current {
  background-color: rgba(249, 115, 22, 0.65) !important;
  outline: 1px solid #f97316 !important;
  border-radius: 2px;
}

/* CodeMirror overrides to integrate with TaleWeaver dark theme */
/* Inline: the editor grows with its content up to --cm-max-height, then scrolls. */
.codemirror-wrapper .CodeMirror {
  height: auto !important;
  min-height: var(--cm-min-height, 120px);
  max-height: var(--cm-max-height, none);
  background-color: transparent !important;
  color: #e2e8f0 !important;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace !important;
  font-size: 12px !important;
  line-height: 1.6 !important;
  padding: 4px 0;
}

.codemirror-wrapper .CodeMirror-scroll {
  height: auto !important;
  min-height: var(--cm-min-height, 120px);
  max-height: var(--cm-max-height, none);
}

/* Fullscreen: the canvas has a fixed height, so the editor fills it and scrolls inside. */
.codemirror-wrapper.codemirror-fill,
.codemirror-wrapper.codemirror-fill .CodeMirror,
.codemirror-wrapper.codemirror-fill .CodeMirror-scroll {
  height: 100% !important;
  max-height: none;
}

.codemirror-wrapper .CodeMirror-gutters {
  background-color: rgba(6, 9, 17, 0.7) !important;
  border-right: 1px solid rgba(255, 255, 255, 0.08) !important;
  padding-right: 4px;
}

.codemirror-wrapper .CodeMirror-linenumber {
  color: #475569 !important;
  font-size: 11px;
}

.codemirror-wrapper .CodeMirror-cursor {
  border-left: 2px solid #10b981 !important;
}

.codemirror-wrapper .CodeMirror-selected {
  background-color: rgba(52, 211, 153, 0.2) !important;
}

.codemirror-wrapper .cm-keyword {
  color: #fbbf24 !important; /* amber-400 */
  font-weight: bold;
}

.codemirror-wrapper .cm-string {
  color: #34d399 !important; /* emerald-400 */
}

.codemirror-wrapper .cm-number {
  color: #38bdf8 !important; /* sky-400 */
}

.codemirror-wrapper .cm-comment {
  color: #64748b !important; /* slate-500 */
  font-style: italic;
}

.codemirror-wrapper .cm-variable {
  color: #f1f5f9 !important;
}

.codemirror-wrapper .cm-builtin {
  color: #c084fc !important; /* purple-400 */
}

.codemirror-wrapper .cm-def {
  color: #60a5fa !important; /* blue-400 */
}

.codemirror-wrapper .cm-operator {
  color: #f43f5e !important; /* rose-500 */
}

/* CodeMirror Autocomplete / IntelliSense Popup Theme */
.CodeMirror-hints {
  position: absolute;
  z-index: 99999;
  background-color: #0f172a !important; /* slate-900 */
  border: 1px solid rgba(251, 191, 36, 0.3) !important; /* amber-400 border */
  border-radius: 8px !important;
  box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.6), 0 8px 10px -6px rgba(0, 0, 0, 0.5) !important;
  padding: 4px !important;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace !important;
  font-size: 11px !important;
  max-height: 240px !important;
  max-width: 540px !important;
  overflow-y: auto !important;
}

.CodeMirror-hint {
  color: #cbd5e1 !important;
  border-radius: 4px !important;
  padding: 4px 6px !important;
  white-space: nowrap !important;
  cursor: pointer !important;
}

li.CodeMirror-hint-active {
  background-color: rgba(245, 158, 11, 0.2) !important; /* amber-500/20 */
  color: #fbbf24 !important; /* amber-400 */
}

.tw-hint-item {
  display: flex !important;
  align-items: center !important;
  gap: 6px !important;
}

.tw-hint-badge {
  font-size: 9px !important;
  font-weight: 800 !important;
  padding: 1px 4px !important;
  border-radius: 3px !important;
  text-transform: uppercase !important;
  letter-spacing: 0.05em !important;
}

.tw-hint-method {
  background-color: rgba(96, 165, 250, 0.2) !important;
  color: #60a5fa !important;
  border: 1px solid rgba(96, 165, 250, 0.3) !important;
}

.tw-hint-prop {
  background-color: rgba(52, 211, 153, 0.2) !important;
  color: #34d399 !important;
  border: 1px solid rgba(52, 211, 153, 0.3) !important;
}

.tw-hint-ns {
  background-color: rgba(245, 158, 11, 0.2) !important;
  color: #fbbf24 !important;
  border: 1px solid rgba(245, 158, 11, 0.3) !important;
}

.tw-hint-name {
  font-weight: 700 !important;
  color: #f8fafc !important;
}

.CodeMirror-hint-active .tw-hint-name {
  color: #fde68a !important;
}

.tw-hint-sig {
  color: #94a3b8 !important;
  font-size: 10px !important;
}

.tw-hint-doc {
  color: #64748b !important;
  font-size: 10px !important;
  margin-left: auto !important;
  padding-left: 12px !important;
  font-style: italic !important;
  max-width: 220px !important;
  overflow: hidden !important;
  text-overflow: ellipsis !important;
}
</style>
