import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const tempFiles = []

function transpileToTemp(relativePath, rewrites = {}) {
  let source = readFileSync(new URL(relativePath, import.meta.url), 'utf8')
  for (const [from, to] of Object.entries(rewrites)) {
    source = source.replaceAll(from, to)
  }
  const js = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  const temp = new URL(`./__temp_chat_${tempFiles.length}.mjs`, import.meta.url)
  writeFileSync(temp, js)
  tempFiles.push(temp)
  return temp
}

after(() => {
  for (const file of tempFiles) {
    try {
      unlinkSync(file)
    } catch {
      // best-effort cleanup
    }
  }
})

const skinTemp = transpileToTemp('../src/skins/skinRegistry.ts')
const skinFilename = skinTemp.pathname.split('/').pop()
const initialsTemp = transpileToTemp('../src/utils/characterInitials.ts', {
  '@/skins/skinRegistry': `./${skinFilename}`,
})
const { characterInitials, getSavedChatSkin, saveChatSkin } = await import(initialsTemp.href)

test('characterInitials handles single, multi-word, and empty names', () => {
  assert.equal(characterInitials('Aria'), 'AR')
  assert.equal(characterInitials('Mira Vex'), 'MV')
  assert.equal(characterInitials('  Sir   Bramwell  of  Oak  '), 'SB')
  assert.equal(characterInitials(''), '?')
})

test('getSavedChatSkin defaults to classic without storage and saveChatSkin is safe', () => {
  assert.equal(getSavedChatSkin(), 'classic')
  saveChatSkin('noir')
})

test('characterChatService exposes SSE frame extraction and stream handlers', () => {
  const serviceSource = readFileSync(
    new URL('../src/services/characterChatService.ts', import.meta.url),
    'utf8',
  )
  assert.ok(serviceSource.includes('extractSseFrames'))
  assert.ok(serviceSource.includes('reply_start'))
  assert.ok(serviceSource.includes('reply_delta'))
  assert.ok(serviceSource.includes('continue_group'))
})
