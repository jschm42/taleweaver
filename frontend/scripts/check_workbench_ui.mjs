#!/usr/bin/env node
/**
 * Workbench UI convention check (docs/specs/workbench_ui.md, .claude/rules/frontend-ui.md).
 *
 * Scans the folders that are already migrated to the Workbench design system and reports
 * styling that bypasses the tokens: arbitrary font sizes and colors, raw Tailwind palette
 * colors, hex colors, `font-black`, custom letter spacing and off-scale radii.
 * Native browser dialogs are checked frontend-wide by eslint (`no-alert`).
 *
 * Add a folder to MIGRATED once it is migrated, so it cannot regress.
 * Usage: node scripts/check_workbench_ui.mjs [file-or-folder ...]
 * Exit code: number of findings (0 = clean).
 */
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = resolve(fileURLToPath(new URL('..', import.meta.url)))

export const MIGRATED = [
  'src/components/ui',
  'src/components/workbench',
  'src/views/dev',
  'src/components/admin',
  'src/views/AdminView.vue',
  // Character library ("My characters")
  'src/views/CharacterLibraryView.vue',
  'src/components/characters',
  // The player's own music ("My music")
  'src/views/MusicLibraryView.vue',
  'src/components/music',
  // Talewyrd card & dice game (experimental K2)
  'src/views/CardCollectionView.vue',
  'src/views/DeckLibraryView.vue',
  'src/views/ArenaLibraryView.vue',
  'src/components/cards',
  // Setup assistant and the OpenRouter sign-in
  'src/components/setup-wizard',
  'src/components/openrouter',
  'src/views/OpenRouterCallbackView.vue',
  // Creation (phase 5)
  'src/views/CreateAdventureView.vue',
  'src/components/create-adventure',
  'src/composables/createAdventure',
  // Shared fields of admin and setup wizard
  'src/components/common/ModelCombobox.vue',
  'src/components/common/OpenAICompatibleTtsFields.vue',
  'src/components/common/BrowserVoiceFields.vue',
  'src/components/common/ElevenLabsVoiceField.vue',
  // Editor shell (phase 2); the tab components inside the pages follow in phases 3 and 4
  'src/views/AdventureEditorView.vue',
  'src/components/editor/pages',
  'src/components/editor/region-builder',
  'src/components/editor/regions',
  'src/components/editor/scenes',
  'src/components/editor/ScenesTab.vue',
  'src/composables/regionBuilder',
  'src/components/editor/EditorModals.vue',
  'src/components/editor/assistant',
  'src/components/editor/editorNavigation.ts',
  'src/composables/editor',
  // Entity form (phase 4)
  'src/components/editor/entity',
  'src/components/editor/EditEntityModal.vue',
  // Editor pages (phase 4)
  'src/components/editor/overview',
  'src/components/editor/DefeatRuleSettings.vue',
  'src/components/editor/chapters',
  'src/components/editor/quests',
  'src/components/editor/awards',
  'src/components/editor/time',
  'src/components/editor/protagonist',
  'src/components/editor/SoftRulesEditor.vue',
  'src/components/editor/SequenceScriptsEditor.vue',
  // Shared fields used by the entity form
  'src/components/editor/AppearanceField.vue',
  'src/components/editor/EditorIdInput.vue',
  'src/components/editor/EntityImagePreview.vue',
  'src/components/editor/EntityReferenceCombobox.vue',
  'src/components/editor/HardRuleTriggersEditor.vue',
  'src/components/editor/InteractTriggerFields.vue',
  'src/components/editor/NpcCombatProfile.vue',
  'src/components/editor/NpcCombatSettings.vue',
  'src/components/editor/NpcCompanionSettings.vue',
  'src/components/editor/NpcVoicePicker.vue',
  'src/components/editor/ReceiveItemTriggerFields.vue',
  'src/components/editor/RecipeEditorPanel.vue',
  'src/components/editor/RecruitTriggerFields.vue',
  'src/components/editor/ReferenceTextarea.vue',
  'src/components/editor/SpecialAttackForm.vue',
  'src/components/editor/SpecialAttacksEditor.vue',
  'src/components/editor/SwitchStatesEditor.vue',
  'src/components/editor/WeaponCombatSettings.vue',
]

const PALETTE =
  'slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose'

export const RULES = [
  {
    id: 'arbitrary-text',
    pattern: /\btext-\[[^\]]+\]/g,
    message: 'Arbitrary text size or color; use a wb-* type class or a wb-* color.',
  },
  {
    id: 'arbitrary-color',
    pattern: /\b(?:bg|border|ring|from|via|to|fill|stroke|shadow|outline|divide)-\[(?:#|rgb|hsl)[^\]]*\]/g,
    message: 'Arbitrary color; use a wb-* token.',
  },
  {
    id: 'palette-color',
    pattern: new RegExp(
      `\\b(?:bg|text|border|ring|ring-offset|from|via|to|fill|stroke|shadow|outline|divide|placeholder|accent|caret|decoration)-(?:${PALETTE})-\\d{2,3}\\b`,
      'g',
    ),
    message: 'Raw Tailwind palette color; use a semantic wb-* color.',
  },
  {
    id: 'hex-color',
    pattern: /(?<![\w&])#[0-9a-fA-F]{3,8}\b/g,
    message: 'Hex color; add or use a token in src/assets/workbench.css.',
  },
  { id: 'font-black', pattern: /\bfont-black\b/g, message: 'font-black is not part of the type scale.' },
  {
    id: 'tracking',
    pattern: /\btracking-(?:\[[^\]]+\]|widest|wider|wide|tighter|tight)\b/g,
    message: 'Custom letter spacing; only wb-overline is spaced.',
  },
  {
    id: 'radius',
    pattern: /\brounded(?:-(?:t|b|l|r|tl|tr|bl|br))?-(?:sm|lg|2xl|3xl|\[[^\]]+\])\b/g,
    message: 'Off-scale radius; use rounded-md (controls) or rounded-xl (cards, dialogs).',
  },
]

function collectFiles(target) {
  const stat = statSync(target, { throwIfNoEntry: false })
  if (!stat) {
    return []
  }
  if (stat.isFile()) {
    return /\.(vue|ts|css)$/.test(target) ? [target] : []
  }
  return readdirSync(target).flatMap((name) => collectFiles(join(target, name)))
}

/** Returns the findings of one file's text. */
export function checkText(text) {
  const findings = []
  const lines = text.split(/\r?\n/)
  lines.forEach((line, index) => {
    if (line.includes('workbench-ui-ignore')) {
      return
    }
    for (const rule of RULES) {
      for (const match of line.matchAll(rule.pattern)) {
        findings.push({ line: index + 1, rule: rule.id, match: match[0], message: rule.message })
      }
    }
  })
  return findings
}

function main(args) {
  const targets = (args.length ? args : MIGRATED).map((target) => resolve(ROOT, target))
  let total = 0
  for (const file of targets.flatMap(collectFiles)) {
    for (const finding of checkText(readFileSync(file, 'utf8'))) {
      total += 1
      const where = `${relative(ROOT, file).replaceAll('\\', '/')}:${finding.line}`
      console.log(`${where}  [${finding.rule}] ${finding.match}  ${finding.message}`)
    }
  }
  console.log(total === 0 ? 'Workbench UI check: clean.' : `Workbench UI check: ${total} finding(s).`)
  return total
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = Math.min(main(process.argv.slice(2)), 255)
}
