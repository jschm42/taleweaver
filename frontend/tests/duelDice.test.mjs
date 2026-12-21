import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const file = new URL('./__temp_duelDice.mjs', import.meta.url)
const source = readFileSync(new URL('../src/utils/duelDice.ts', import.meta.url), 'utf8')
writeFileSync(
  file,
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText,
)
after(() => unlinkSync(file))
const { attackDieBonus, diceFromLog, rollTime, tumbleTiming } = await import(file.href)

const event = (kind, side, meta = {}) => ({ round_number: 1, side, kind, text: '', meta: { side, ...meta } })
const d6 = (value) => ({ sides: 6, raw_value: value, is_star: value === 'STAR' })
const roll = (side, ...values) => event('roll', side, { dice: values.map(d6) })

test('nothing rolled yet', () => {
  assert.deepEqual(diceFromLog([roll('player', 1)], 'opponent'), { dice: [], turnOver: false })
})

test('spent dice name their use, the others stay available', () => {
  const log = [
    roll('opponent', 2, 'STAR', 5, 1),
    event('reroll', 'opponent', { die_index: 0, sides: 6, value: 6, is_star: false }),
    event('assign', 'opponent', { die_index: 1, value: 4, is_star: true }),
    event('ability', 'opponent', { die_index: 2, value: 5 }),
    event('ember', 'opponent', { amount: 2 }),
  ]
  const { dice, turnOver } = diceFromLog(log, 'opponent')
  assert.deepEqual(dice.map((die) => [die.raw_value, die.use, die.star_value]), [
    [6, null, null],
    ['STAR', 'attack', 4],
    [5, 'ability', null],
    [1, null, null],
  ])
  assert.equal(turnOver, false)
})

test('the roll stays visible in the next turn and ignores the dice of the other side', () => {
  const log = [
    roll('opponent', 3, 3),
    event('ember', 'opponent', { source: 'die_trade', die_index: 0 }),
    event('turn_start', 'player'),
    roll('player', 1, 2),
    event('assign', 'player', { die_index: 1, value: 2 }),
  ]
  const { dice, turnOver } = diceFromLog(log, 'opponent')
  assert.deepEqual(dice.map((die) => die.use), ['ember', null])
  assert.equal(turnOver, true)
})

test('sacrificed dice are spent together', () => {
  const { dice } = diceFromLog(
    [roll('opponent', 2, 5, 1), event('sacrifice', 'opponent', { die_indices: [0, 2] })],
    'opponent',
  )
  assert.deepEqual(dice.map((die) => die.use), ['sacrifice', null, 'sacrifice'])
})

test('an attack die adds 1, from a 5 on 2, and Lucky one more', () => {
  assert.deepEqual([1, 4, 5, 6].map((value) => attackDieBonus(value, [])), [1, 1, 2, 2])
  assert.equal(attackDieBonus(6, ['LUCKY']), 3)
})

test('only the rolled dice tumble, one after the other, within the time of the roll', () => {
  const ms = (timing, name) => Number.parseInt(timing[name], 10)
  const last = tumbleTiming({ indices: [0, 1, 2], speed: 1 }, 2)
  assert.equal(ms(last, '--duel-roll-time') + ms(last, '--duel-roll-delay'), rollTime(3))
  const reroll = { indices: [2], speed: 2 }
  assert.equal(tumbleTiming(reroll, 0), null)
  assert.equal(ms(tumbleTiming(reroll, 2), '--duel-roll-delay'), 0)
  assert.equal(ms(tumbleTiming(reroll, 2), '--duel-roll-time') * 2, rollTime(1))
  assert.equal(tumbleTiming(null, 0), null)
})

test('dice paid for a card are spent', () => {
  const log = [roll('player', 1, 1, 6), event('play', 'player', { die_indices: [0, 1] }), event('play', 'player')]
  assert.deepEqual(diceFromLog(log, 'player').dice.map((die) => die.use), ['sacrifice', 'sacrifice', null])
})

test('the roll-off shows one die per side until the first turn starts', () => {
  const throwOf = (player, opponent) => ({ kind: 'roll_off', side: null, round_number: 1, text: '', meta: { sides: 6, player, opponent } })
  const log = [throwOf(3, 3), throwOf(2, 5)]
  assert.deepEqual(diceFromLog(log, 'player').dice.map((die) => die.raw_value), [2])
  assert.deepEqual(diceFromLog(log, 'opponent').dice.map((die) => die.raw_value), [5])
  const begun = [...log, { kind: 'turn_start', side: 'player', round_number: 1, text: '', meta: { side: 'player' } }]
  assert.deepEqual(diceFromLog(begun, 'opponent').dice, [])
})
