import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const transpile = (util, name) => {
  const source = readFileSync(new URL(`../src/utils/${util}.ts`, import.meta.url), 'utf8')
  const js = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  const file = new URL(`./${name}`, import.meta.url)
  writeFileSync(file, js.replace('@/utils/cardGlossary', './__temp_rulesGlossary.mjs').replace('@/utils/discardScaling', './__temp_rulesScaling.mjs').replace('@/utils/cardPower', './__temp_rulesPower.mjs'))
  after(() => { try { unlinkSync(file) } catch { /* best-effort cleanup */ } })
  return file
}
transpile('discardScaling', '__temp_rulesScaling.mjs')
transpile('cardPower', '__temp_rulesPower.mjs')
transpile('cardGlossary', '__temp_rulesGlossary.mjs')
const tempFile = transpile('cardRulesClient', '__temp_cardRulesClient.mjs')
const { renderCardRulesText, targetOptions, evaluateCardBudget } = await import(tempFile.href)

test('renderCardRulesText matches backend formatting for fighters, tricks, and seals', () => {
  const fighterText = renderCardRulesText({
    kind: 'FIGHTER',
    duration: null,
    keywords: ['SWIFT', 'TOUGH:2'],
    abilities: [
      {
        trigger: 'ON_DIE_ASSIGNED',
        effect: 'DAMAGE',
        target: 'ENEMY_FIGHTER',
        amount: 2,
        die_min: 5,
        pair: true,
      },
    ],
  })
  assert.equal(
    fighterText,
    'Swift, Tough 2. With a die of 5 or more and if you have a pair: deal 2 damage to an enemy fighter.',
  )

  const sealText = renderCardRulesText({
    kind: 'SEAL',
    duration: 3,
    keywords: [],
    abilities: [
      {
        trigger: 'ON_PLAY',
        effect: 'GRANT_KEYWORD',
        target: 'ALLY_FIGHTER',
        amount: 1,
        keyword: 'SPARK:1',
      },
    ],
  })
  assert.equal(sealText, 'Lasts 3 turns. When played: grant Spark 1 to an allied fighter.')
})

test('evaluateCardBudget mirrors the points and power of the backend', () => {
  const normal = evaluateCardBudget({
    kind: 'FIGHTER',
    cost: 2,
    might: 2,
    endurance: 3,
    keywords: ['SWIFT'],
    abilities: [],
    rarity: 'COMMON',
  })
  assert.equal(normal.budget, 9)
  assert.equal(normal.used, 7.3)
  assert.equal(normal.power, 114)
  assert.equal(normal.rating, 'FAIR')

  const legend = evaluateCardBudget({
    kind: 'TRICK',
    cost: 1,
    might: 0,
    endurance: 0,
    keywords: [],
    abilities: [
      { trigger: 'ON_PLAY', effect: 'DAMAGE', target: 'ALL_ENEMY_FIGHTERS', amount: 4 },
    ],
    rarity: 'LEGENDARY',
  })
  assert.equal(legend.budget, 7)
  assert.equal(legend.used, 7.92)
  assert.equal(legend.rating, 'OVERPOWERED')
})

test('a dice price is named first and raises the budget', () => {
  const text = (dice_price) => renderCardRulesText({ kind: 'TRICK', dice_price, keywords: [], abilities: [] })
  assert.equal(text({ count: 2, die_exact: 6 }), 'Costs 2 dice showing 6.')
  assert.equal(text({ count: 1, die_min: 4 }), 'Costs 1 die of 4 or more.')
  assert.equal(text({ count: 3 }), 'Costs 3 dice.')
  const card = { kind: 'FIGHTER', cost: 1, might: 1, endurance: 1, keywords: [], abilities: [], rarity: 'COMMON' }
  assert.equal(evaluateCardBudget({ ...card, dice_price: { count: 2 } }).budget, 10)
  assert.equal(evaluateCardBudget({ ...card, dice_price: { count: 1, die_exact: 6 } }).budget, 10.08)
})

test('a growing fighter reads and costs the same as on the server', () => {
  const golem = {
    kind: 'FIGHTER', cost: 3, might: 1, endurance: 4, keywords: ['WALL:1'], rarity: 'UNCOMMON',
    abilities: [{ trigger: 'ON_SACRIFICE', effect: 'GRANT_KEYWORD', target: 'SELF', amount: 1, keyword: 'WALL:1', dice_cost: 1 }],
  }
  assert.equal(renderCardRulesText(golem), 'Wall 1. Each sacrificed die: +1 Wall.')
  assert.equal(evaluateCardBudget(golem).used, 10.9)
})

test('a discard pile scales the rules text and the budget like the backend', () => {
  const trick = (per_discard) => ({
    kind: 'TRICK', cost: 2, might: null, endurance: null, duration: null, rarity: 'COMMON', keywords: [],
    abilities: [{ trigger: 'ON_PLAY', effect: 'DAMAGE', target: 'ENEMY_FIGHTER', amount: 1, per_discard }],
  })
  const scaled = trick({ pile: 'OWN', cards: 2 })
  assert.equal(renderCardRulesText(scaled), 'When played: deal 1 damage to an enemy fighter for every 2 cards in your discard pile.')
  const base = evaluateCardBudget(trick(null))
  assert.equal(evaluateCardBudget(scaled).used, 2 * base.used)
})

test('reactions name their limit in the rules text and weigh on the budget', () => {
  const veteran = (trigger) => ({
    kind: 'FIGHTER', cost: 3, might: 2, endurance: 5, duration: null, rarity: 'UNCOMMON', keywords: [],
    abilities: [{ trigger, effect: 'MIGHT_MOD', target: 'SELF', amount: 1 }],
  })
  assert.equal(renderCardRulesText(veteran('ON_DAMAGED')), 'When damaged (once per round): give this fighter +1 Might.')
  assert.equal(evaluateCardBudget(veteran('ON_DAMAGED')).used, 9.6)
  assert.equal(evaluateCardBudget(veteran('ON_HEALED')).used, 9.15)
})

test('destroying and breaking read and cost the same as on the server', () => {
  const trick = (effect, target, amount) => ({
    kind: 'TRICK', cost: 3, might: 0, endurance: 0, duration: null, rarity: 'RARE', keywords: [],
    abilities: [{ trigger: 'ON_PLAY', effect, target, amount }],
  })
  const destroy = trick('DESTROY', 'ENEMY_FIGHTER', 4)
  assert.equal(renderCardRulesText(destroy), 'When played: destroy an enemy fighter.')
  assert.equal(evaluateCardBudget(destroy).used, 6)
  const breaking = trick('BREAK_SEAL', 'ENEMY_SEAL', 1)
  assert.equal(renderCardRulesText(breaking), 'When played: break an enemy seal.')
  assert.equal(evaluateCardBudget(breaking).used, 1.5)
  assert.deepEqual(targetOptions('BREAK_SEAL').map((option) => option.value), ['ENEMY_SEAL'])
  assert.equal(targetOptions('DESTROY').some((option) => option.value === 'ENEMY_SEAL'), false)
})
