import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

function transpile(relPath) {
  const source = readFileSync(new URL(relPath, import.meta.url), 'utf8')
  return ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
}

const tempFiles = []
function writeTemp(name, content) {
  const file = new URL(`./${name}`, import.meta.url)
  writeFileSync(file, content)
  tempFiles.push(file)
  return file
}

after(() => {
  for (const file of tempFiles) {
    try { unlinkSync(file) } catch { /* best-effort cleanup */ }
  }
})

const promptUtilsFile = writeTemp(
  '__temp_promptUtils.mjs',
  transpile('../src/components/game/prompts/promptUtils.ts'),
)
const switchStateSrc = transpile('../src/components/game/immersive/switchState.ts')
  .replace('../prompts/promptUtils', `./${promptUtilsFile.pathname.split('/').pop()}`)
const switchStateFile = writeTemp('__temp_switchState.mjs', switchStateSrc)
const gameCmdSrc = transpile('../src/services/gameCommandService.ts')
  .replace('@/components/game/immersive/switchState', `./${switchStateFile.pathname.split('/').pop()}`)
  .replace('@/utils/timeSkip', '../src/utils/timeSkip.ts')
const gameCmdFile = writeTemp('__temp_gameCommandService.mjs', gameCmdSrc)

const { hasSwitchConfig, isDedicatedSwitch } = await import(switchStateFile.href)
const { gameCommandService } = await import(gameCmdFile.href)

const lantern = {
  id: 'LANTERN',
  entity_type: 'OBJECT',
  item_type: 'TOOL',
  name: 'Brass Lantern',
  is_portable: true,
  metadata_json: { switch: { states: ['UNLIT', 'LIT'], initial_state: 'UNLIT' } },
}

const lockedContainer = {
  id: 'MICROWAVE',
  entity_type: 'OBJECT',
  item_type: 'CONTAINER',
  name: 'Microwave',
  locked: true,
  is_portable: false,
  metadata_json: { switch: { states: ['OFF', 'COOK'], initial_state: 'OFF' } },
}

const recipe = {
  id: 'LANTERN_RECIPE',
  entity_type: 'OBJECT',
  item_type: 'CONSTRUCTABLE',
  name: 'Lantern recipe',
  metadata_json: { switch: { states: ['OFF', 'ON'] } },
}

test('hasSwitchConfig and isDedicatedSwitch handle all item types', () => {
  assert.equal(hasSwitchConfig(lantern), true)
  assert.equal(isDedicatedSwitch(lantern), false)
  assert.equal(hasSwitchConfig({ item_type: 'SWITCH' }), true)
  assert.equal(isDedicatedSwitch({ item_type: 'SWITCH' }), true)
  assert.equal(hasSwitchConfig({ item_type: 'CONTAINER_SWITCH' }), true)
  assert.equal(isDedicatedSwitch({ item_type: 'CONTAINER_SWITCH' }), false)
  assert.equal(hasSwitchConfig(recipe), false)
})

test('clicking a portable item with switch states still auto-takes it', () => {
  assert.equal(gameCommandService.shouldAutoTakeOnEntityClick(lantern), true)
  assert.equal(
    gameCommandService.shouldAutoTakeOnEntityClick({ ...lantern, item_type: 'SWITCH' }),
    false,
  )
})

test('context menus offer Switch / Flip on non-switch items with switch states', () => {
  const sceneMenu = gameCommandService.buildContextMenu(lantern)
  assert.ok(sceneMenu.items.some((i) => i.label === 'Switch / Flip'))
  assert.ok(sceneMenu.items.some((i) => i.label === 'Combine'))

  const invMenu = gameCommandService.buildInventoryContextMenu({ ...lantern, equipped_slot: 'OffHand' })
  assert.ok(invMenu.items.some((i) => i.label === 'Switch / Flip'))

  const lockedMenu = gameCommandService.buildContextMenu(lockedContainer)
  assert.equal(lockedMenu.items.some((i) => i.label === 'Switch / Flip'), false)

  const recipeMenu = gameCommandService.buildContextMenu(recipe)
  assert.equal(recipeMenu.items.some((i) => i.label === 'Switch / Flip'), false)
})
