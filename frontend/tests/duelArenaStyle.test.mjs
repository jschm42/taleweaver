import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8')
const file = new URL('./__temp_arenaStyle.mjs', import.meta.url)
const source = read('../src/components/portal/cards/arena/arenaStyle.ts').replace(
  /import .*palette'/,
  `const COLORS = { ink: 0, panel: 0x102030, panelLight: 0, gold: 0, player: 0x50a0f0, enemy: 0 }
const fonts = []
const applySkinColors = () => {}
const setArenaFont = (font) => fonts.push(font)
export { COLORS, fonts }`,
)
writeFileSync(
  file,
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText,
)
after(() => unlinkSync(file))
const { applyArenaStyle, duelStyle, mixColors, parseHex, COLORS, fonts } = await import(file.href)

const css = read('../src/skins/duelArena.css')
const registry = read('../src/skins/skinRegistry.ts')
const skinIds = [...registry.match(/SKIN_IDS = \[([^\]]+)\]/)[1].matchAll(/'(\w+)'/g)].map((m) => m[1])
const blockOf = (id) => css.split(id === 'classic' ? '.tw-duel {' : `.tw-duel[data-skin='${id}'] {`)[1]?.split('\n}')[0]

test('every design of the game view has an arena the board can read', () => {
  assert.equal(skinIds.length, 12)
  for (const id of skinIds) {
    const block = blockOf(id)
    assert.ok(block, `${id} has no arena`)
    for (const token of ['panel', 'panel-light', 'ink', 'gold', 'player', 'enemy']) {
      const value = block.match(new RegExp(`--duel-${token}: ([^;]+);`))?.[1] ?? ''
      assert.notEqual(parseHex(value), null, `${id}: --duel-${token} is "${value}"`)
    }
    assert.match(block, /--duel-font: '[^']+';/, id)
    assert.match(block, /--duel-radius: \d+px;/, id)
    assert.match(block, /--duel-floor:/, id)
  }
})

test('colors are blended per channel', () => {
  assert.equal(mixColors(0x000000, 0xffffff, 0), 0x000000)
  assert.equal(mixColors(0x000000, 0xffffff, 1), 0xffffff)
  assert.equal(mixColors(0x102030, 0x50a0f0, 0.5), 0x306090)
})

test('the board takes font, shape and colors from the tokens and keeps its defaults without them', () => {
  const tokens = { '--duel-font': " 'Special Elite'", '--duel-radius': ' 2px', '--duel-gold': ' #e6d9b0' }
  globalThis.getComputedStyle = () => ({ getPropertyValue: (name) => tokens[name] ?? '' })
  assert.equal(applyArenaStyle({}), 'Special Elite')
  assert.deepEqual(fonts, ['Special Elite'])
  assert.equal(duelStyle.radius, 2)
  assert.equal(COLORS.gold, 0xe6d9b0)
  assert.equal(COLORS.player, 0x50a0f0)

  globalThis.getComputedStyle = () => ({ getPropertyValue: () => '' })
  assert.equal(applyArenaStyle({}), 'Acme')
  assert.equal(duelStyle.radius, 12)
})
