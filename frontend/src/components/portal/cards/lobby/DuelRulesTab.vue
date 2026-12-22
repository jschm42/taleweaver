<script setup lang="ts">
import DOMPurify from 'dompurify'
import rulesMarkdown from '@/content/taleclash_rules.md?raw'

function inline(text: string): string {
  const escaped = text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
  return escaped
    .replace(/\*\*(.+?)\*\*/g, '<strong class="font-semibold text-white">$1</strong>')
    .replace(/\*(.+?)\*/g, '<em class="italic text-slate-200">$1</em>')
    .replace(/`(.+?)`/g, '<code class="rounded bg-white/10 px-1 py-0.5 text-xs text-amber-200">$1</code>')
}

function renderMarkdown(md: string): string {
  const lines = md.replace(/\r\n/g, '\n').split('\n')
  const out: string[] = []
  let listTag: 'ul' | 'ol' | null = null
  let inTable = false

  const closeList = (): void => {
    if (listTag) {
      out.push(`</${listTag}>`)
      listTag = null
    }
  }
  const closeTable = (): void => {
    if (inTable) {
      out.push('</tbody></table></div>')
      inTable = false
    }
  }

  for (let i = 0; i < lines.length; i += 1) {
    const raw = lines[i].trim()
    if (!raw) {
      closeList()
      closeTable()
      continue
    }
    if (raw.startsWith('|') && raw.endsWith('|')) {
      closeList()
      const cells = raw.slice(1, -1).split('|').map((c) => c.trim())
      // Keep ':' before '-' so Tailwind does not scan the character class as an arbitrary CSS property.
      if (cells.every((c) => /^[:\s-]+$/.test(c))) continue
      if (!inTable) {
        out.push('<div class="overflow-x-auto"><table class="w-full border-collapse text-left text-sm"><thead><tr>')
        out.push(...cells.map((c) => `<th class="border-b border-white/15 px-3 py-2 font-semibold text-amber-200">${inline(c)}</th>`))
        out.push('</tr></thead><tbody>')
        inTable = true
        continue
      }
      out.push('<tr>')
      out.push(...cells.map((c) => `<td class="border-b border-white/5 px-3 py-2 text-slate-300">${inline(c)}</td>`))
      out.push('</tr>')
      continue
    }
    closeTable()
    if (raw.startsWith('# ')) {
      closeList()
      out.push(`<h3 class="font-fantasy text-2xl font-bold text-white">${inline(raw.slice(2))}</h3>`)
    } else if (raw.startsWith('## ')) {
      closeList()
      out.push(`<h4 class="mt-6 font-fantasy text-lg font-bold text-amber-200">${inline(raw.slice(3))}</h4>`)
    } else if (raw.startsWith('- ')) {
      if (listTag !== 'ul') {
        closeList()
        out.push('<ul class="list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-slate-300">')
        listTag = 'ul'
      }
      out.push(`<li>${inline(raw.slice(2))}</li>`)
    } else if (/^\d+\.\s+/.test(raw)) {
      if (listTag !== 'ol') {
        closeList()
        out.push('<ol class="list-decimal space-y-1.5 pl-5 text-sm leading-relaxed text-slate-300">')
        listTag = 'ol'
      }
      out.push(`<li>${inline(raw.replace(/^\d+\.\s+/, ''))}</li>`)
    } else {
      closeList()
      out.push(`<p class="text-sm leading-relaxed text-slate-300">${inline(raw)}</p>`)
    }
  }
  closeList()
  closeTable()
  return DOMPurify.sanitize(out.join('\n'))
}

const html = renderMarkdown(rulesMarkdown)
</script>

<template>
  <article
    class="space-y-3 rounded-3xl border border-white/10 bg-slate-900/70 p-6 sm:p-8"
    v-html="html"
  />
</template>
