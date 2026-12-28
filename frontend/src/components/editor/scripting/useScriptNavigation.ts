/**
 * Function outline and id insertion of the script editor. Works on the CodeMirror instance or,
 * when the CDN is not reachable, on the fallback textarea.
 */
import { computed, nextTick, toRaw, type Ref } from 'vue'
import type { CmEditor } from '@/components/editor/scripting/codeMirrorTypes'
import { idLiteral } from '@/components/editor/scripting/scriptEntities'
import type { OutlineFunction } from '@/types/scriptOutline'
import { parseScriptOutline } from '@/utils/scriptOutlineParser'

const SCROLL_MARGIN_PX = 60

export function useScriptNavigation(
  cmRef: Ref<CmEditor | null>,
  textareaRef: Ref<HTMLTextAreaElement | null>,
  code: Ref<string>,
  updateCode: (code: string) => void,
) {
  const functions = computed<OutlineFunction[]>(() => parseScriptOutline(code.value))

  function jumpTo(fn: OutlineFunction): void {
    const cm = toRaw(cmRef.value)
    if (cm) {
      const pos = { line: fn.line - 1, ch: fn.column }
      cm.setCursor(pos)
      cm.scrollIntoView({ from: pos, to: pos }, SCROLL_MARGIN_PX)
      cm.focus()
      return
    }
    const lineStart = code.value.split('\n').slice(0, fn.line - 1).join('\n').length + (fn.line > 1 ? 1 : 0)
    textareaRef.value?.focus()
    textareaRef.value?.setSelectionRange(lineStart + fn.column, lineStart + fn.column)
  }

  /** Puts the id at the cursor or over the selection, quoted unless it lands in a string. */
  async function insertId(id: string): Promise<void> {
    const cm = toRaw(cmRef.value)
    if (cm) {
      const from = cm.getCursor('from')
      const to = cm.getCursor('to')
      cm.replaceSelection(idLiteral(id, cm.getLine(from.line).charAt(from.ch - 1), cm.getLine(to.line).charAt(to.ch)), 'end')
      await nextTick()
      cm.focus()
      return
    }
    const textarea = textareaRef.value
    if (!textarea) return
    const { value, selectionStart: start, selectionEnd: end } = textarea
    const literal = idLiteral(id, value.charAt(start - 1), value.charAt(end))
    updateCode(value.slice(0, start) + literal + value.slice(end))
    await nextTick()
    textarea.focus()
    textarea.setSelectionRange(start + literal.length, start + literal.length)
  }

  return { functions, jumpTo, insertId }
}
