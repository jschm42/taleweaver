import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const file = new URL('./__temp_duelSeals.mjs', import.meta.url)
const source = readFileSync(new URL('../src/utils/duelSeals.ts', import.meta.url), 'utf8')
writeFileSync(
  file,
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText,
)
after(() => unlinkSync(file))
const { sealDuration, sealsFromLog } = await import(file.href)

const event = (kind, side, meta = {}) => ({ round_number: 1, side, kind, text: '', meta: { side, ...meta } })
const seal = (side, uid, turns) =>
  event('play', side, { card_kind: 'SEAL', uid, card_id: `CARD_${uid}`, card_name: uid, remaining_turns: turns })
const brief = (log, side = 'player') => sealsFromLog(log, side).map(({ uid, turnsLeft }) => [uid, turnsLeft])

test('seals count down when the other side begins its turn', () => {
  const log = [seal('player', 'a', 3), seal('player', 'b', null), seal('opponent', 'x', 2)]
  assert.deepEqual(brief(log), [['a', 3], ['b', null]])
  log.push(event('turn_start', 'opponent'))
  assert.deepEqual(brief(log), [['a', 2], ['b', null]])
  assert.deepEqual(brief(log, 'opponent'), [['x', 2]])
  log.push(event('turn_start', 'player'))
  assert.deepEqual(brief(log), [['a', 2], ['b', null]])
})

test('an expired seal leaves, a replaced one hands its slot to the new seal', () => {
  const log = [seal('player', 'a', 1), seal('player', 'b', 2), seal('player', 'c', 3)]
  const replaced = [...log, event('seal_replace', 'player', { uid: 'b' }), seal('player', 'd', 4)]
  assert.deepEqual(brief(replaced).map(([uid]) => uid), ['a', 'd', 'c'])
  assert.deepEqual(brief([...log, event('seal_expire', 'player', { uid: 'a' })]).map(([uid]) => uid), ['b', 'c'])
  assert.deepEqual(brief([...log, event('seal_break', 'player', { uid: 'c' })]).map(([uid]) => uid), ['a', 'b'])
})

test('other cards are no seals, and durations read as words', () => {
  assert.deepEqual(brief([event('play', 'player', { card_kind: 'FIGHTER', uid: 'f1' })]), [])
  assert.deepEqual([null, 1, 3].map(sealDuration), ['Permanent', '1 turn left', '3 turns left'])
})
