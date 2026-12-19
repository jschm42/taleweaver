import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/utils/cardRulesClient.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const tempFile = new URL('./__temp_cardRulesClient.mjs', import.meta.url)
writeFileSync(tempFile, js)
after(() => { try { unlinkSync(tempFile) } catch { /* best-effort cleanup */ } })
const { renderCardRulesText, evaluateCardBudget } = await import(tempFile.href)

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

test('evaluateCardBudget mirrors backend point formula and flags over-budget cards', () => {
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
  assert.equal(normal.over_budget, false)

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
  assert.equal(legend.over_budget, true)
})
