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
  writeFileSync(file, js.replace('@/utils/discardScaling', './__temp_glossaryScaling.mjs'))
  after(() => { try { unlinkSync(file) } catch { /* best-effort cleanup */ } })
  return file
}
transpile('discardScaling', '__temp_glossaryScaling.mjs')
const tempFile = transpile('cardGlossary', '__temp_cardGlossary.mjs')
const { describeKeyword, describeKeywords, describeAbility, describeScaledNow, isGrowth } = await import(tempFile.href)

const LAST_RITES = { trigger: 'ON_PLAY', effect: 'DAMAGE', target: 'ENEMY_FIGHTER', amount: 1, per_discard: { pile: 'OWN', cards: 1 } }
const CROW = { trigger: 'ON_PLAY', effect: 'DAMAGE', target: 'ENEMY_VITALITY', amount: 1, per_discard: { pile: 'ENEMY', cards: 3 } }

test('an ability that counts a discard pile says so', () => {
  const item = describeAbility(LAST_RITES)
  assert.match(item.description, /deal 1 damage to an enemy fighter for every card in your discard pile/i)
  assert.match(item.details.join(' '), /counts the pile at that moment/i)
  assert.match(describeAbility(CROW).description, /for every 3 cards in your opponent's discard pile/i)
})

test('describeScaledNow gives the worth at the current pile sizes', () => {
  assert.deepEqual(describeScaledNow([LAST_RITES], { own: 4, enemy: 0 }), ['deal 4 damage to an enemy fighter'])
  assert.match(describeScaledNow([CROW], { own: 9, enemy: 8 })[0], /^deal 2 damage/)
  assert.match(describeScaledNow([CROW], { own: 9, enemy: 2 })[0], /^nothing/)
  assert.deepEqual(describeScaledNow([{ ...LAST_RITES, per_discard: null }], { own: 4, enemy: 4 }), [])
})

test('a sacrifice ability that counts a pile is not a growing value', () => {
  const growth = { trigger: 'ON_SACRIFICE', effect: 'MIGHT_MOD', target: 'SELF', amount: 1, dice_cost: 1 }
  assert.equal(isGrowth(growth), true)
  assert.equal(isGrowth({ ...growth, per_discard: { pile: 'OWN', cards: 2 } }), false)
})

test('describeKeyword explains standard and valued keywords case-insensitively', () => {
  const tough = describeKeyword('TOUGH:2')
  assert.equal(tough.key, 'TOUGH')
  assert.equal(tough.label, 'Tough 2')
  assert.match(tough.description, /first hit.*by 2/i)

  const spark = describeKeyword('spark:1')
  assert.equal(spark.key, 'SPARK')
  assert.equal(spark.label, 'Spark 1')
  assert.match(spark.description, /Deals 1 damage/i)

  assert.equal(describeKeyword('SWIFT').label, 'Swift')
  assert.match(describeKeyword('WARDEN').description, /adjacent empty paths/i)
  assert.match(describeKeyword('TWIN').description, /pair/i)
  assert.match(describeKeyword('SLUGGISH').description, /die/i)
})

test('describeKeyword provides a safe fallback for unknown tags', () => {
  const unknown = describeKeyword('MYSTERY_TAG')
  assert.equal(unknown.label, 'Mystery Tag')
  assert.equal(unknown.description, 'Special card keyword.')
})

test('describeAbility formats die_min and pair conditions clearly', () => {
  const info = describeAbility({
    trigger: 'ON_DIE_ASSIGNED',
    effect: 'DAMAGE',
    target: 'ENEMY_FIGHTER',
    amount: 2,
    die_min: 5,
    pair: true,
  })
  assert.equal(info.tag, 'Die 5+: Deal 2')
  assert.match(info.description, /With a die of 5 or more and if you have a pair: deal 2 damage to an enemy fighter\./i)
  assert.ok(info.details.some((d) => d.includes('5 or higher')))
  assert.ok(info.details.some((d) => /pair/i.test(d)))
})

test('describeAbility includes granted keyword explanation for GRANT_KEYWORD', () => {
  const info = describeAbility({
    trigger: 'ON_PLAY',
    effect: 'GRANT_KEYWORD',
    target: 'ALLY_FIGHTER',
    amount: 1,
    keyword: 'TOUGH:2',
  })
  assert.equal(info.tag, 'On play: Grant Tough 2')
  assert.match(info.description, /When played: grant Tough 2 to an allied fighter\./i)
  assert.ok(info.details.some((d) => d.includes('Tough 2:') && d.includes('by 2')))
})

test('a fighter on the board shows its grown values, not those of its card', () => {
  const infos = describeKeywords(['SWIFT', 'WALL:1', 'SWIFT', 'WALL:3', 'THORNS:2'])
  assert.deepEqual(infos.map((info) => info.label), ['Swift', 'Wall 3', 'Thorns 2'])
  assert.match(infos[1].description, /3 less damage.*at least 1/)
})

test('growth is told apart from an ordinary sacrifice', () => {
  const ability = { trigger: 'ON_SACRIFICE', effect: 'GRANT_KEYWORD', target: 'SELF', amount: 1, keyword: 'THORNS:1', dice_cost: 1 }
  assert.equal(describeAbility(ability).description, 'Each sacrificed die: +1 Thorns.')
  assert.match(describeAbility(ability).details[0], /as many as you like/)
  assert.match(describeAbility({ ...ability, dice_cost: 2 }).description, /^Sacrifice 2 dice: grant Thorns 1/)
})
