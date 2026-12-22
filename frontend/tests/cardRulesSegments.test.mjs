import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const UTILS = ['discardScaling', 'cardPower', 'cardGlossary', 'cardRulesClient', 'diceNeed', 'cardRulesSegments']
const tempUrl = (util) => new URL(`./__temp_segments_${util}.mjs`, import.meta.url)
for (const util of UTILS) {
  const source = readFileSync(new URL(`../src/utils/${util}.ts`, import.meta.url), 'utf8')
  const js = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  writeFileSync(tempUrl(util), js.replace(/@\/utils\/(\w+)/g, './__temp_segments_$1.mjs'))
}
after(() => UTILS.forEach((util) => unlinkSync(tempUrl(util))))
const { abilitySegments, cardSegments } = await import(tempUrl('cardRulesSegments').href)
const { needLabel } = await import(tempUrl('diceNeed').href)
const { renderCardRulesText } = await import(tempUrl('cardRulesClient').href)

const ability = (fields) => ({ trigger: 'ON_PLAY', effect: 'DRAW', target: 'SELF', amount: 1, ...fields })
/** Segments as one line, dice in brackets. */
const line = (segments) => segments.map((item) => (typeof item === 'string' ? item : `[${needLabel(item)}]`)).join('')

test('die conditions, sacrifices and growth become dice', () => {
  const cases = [
    [{ trigger: 'ON_DIE_ASSIGNED', die_exact: 6 }, '[1 die showing 6]: draw 1 card.'],
    [{ trigger: 'ON_DIE_ASSIGNED', die_min: 5, pair: true }, '[1 die of 5 or more] if you have a pair: draw 1 card.'],
    [{ trigger: 'ON_DIE_ASSIGNED' }, '[1 die of any face]: draw 1 card.'],
    [{ trigger: 'ON_ATTACK', die_min: 4 }, 'When attacking with [1 die of 4 or more]: draw 1 card.'],
    [{ trigger: 'ON_SACRIFICE', dice_cost: 3 }, '[sacrifice 3 dice]: draw 1 card.'],
    [{ trigger: 'ON_SACRIFICE', dice_cost: 1, effect: 'MIGHT_MOD' }, 'Each [sacrifice 1 die]: +1 Might.'],
  ]
  for (const [fields, expected] of cases) assert.equal(line(abilitySegments(ability(fields))), expected)
})

test('a dice price shows every die it costs', () => {
  const card = { kind: 'SEAL', duration: 3, keywords: [], dice_price: { count: 2, die_exact: 6 }, abilities: [ability()] }
  const segments = cardSegments(card)
  assert.deepEqual(segments[1], { count: 2, exact: 6, min: null, burning: false })
  assert.equal(line(segments), 'Costs [2 dice showing 6]. Lasts 3 turns. When played: draw 1 card.')
})

test('cards without dice read exactly like their rules text', () => {
  const card = {
    kind: 'FIGHTER',
    duration: null,
    keywords: ['SWIFT', 'TOUGH:2'],
    abilities: [
      ability({ per_discard: { pile: 'OWN', cards: 2 } }),
      ability({ trigger: 'ON_TURN_START', pair: true }),
      ability({ trigger: 'ON_DAMAGED' }),
    ],
  }
  assert.equal(line(cardSegments(card)), renderCardRulesText(card))
})
