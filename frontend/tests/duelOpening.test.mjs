import assert from 'node:assert/strict'
import { readFileSync, unlinkSync, writeFileSync } from 'node:fs'
import test, { after } from 'node:test'
import ts from 'typescript'

const file = new URL('./__temp_duelOpening.mjs', import.meta.url)
const source = readFileSync(new URL('../src/utils/duelOpening.ts', import.meta.url), 'utf8')
writeFileSync(
  file,
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText,
)
after(() => unlinkSync(file))
const { openingEvents } = await import(file.href)

const entry = (kind, side = null) => ({ kind, side, round_number: 1, text: '', meta: {} })
const kinds = (log) => openingEvents(log).map((item) => item.kind)
const turn = (side) => [entry('turn_start', side), entry('roll', side)]

test('a duel the player begins only plays the opening line', () => {
  const log = [entry('start'), ...turn('player'), entry('banter', 'opponent')]
  assert.deepEqual(kinds(log), ['banter'])
})

test('the first turn of the opponent is played in full', () => {
  const log = [
    entry('start'), ...turn('opponent'), entry('banter', 'opponent'), entry('play', 'opponent'), ...turn('player'),
  ]
  assert.deepEqual(kinds(log), ['turn_start', 'roll', 'banter', 'play', 'turn_start', 'roll'])
})

test('nothing is replayed once the player has moved', () => {
  const log = [entry('start'), ...turn('opponent'), ...turn('player'), entry('play', 'player')]
  assert.deepEqual(kinds(log), [])
})

test('the roll for the first turn is played, whoever wins it', () => {
  const log = [entry('roll_off'), entry('roll_off'), entry('start'), ...turn('player'), entry('banter', 'opponent')]
  assert.deepEqual(kinds(log), ['roll_off', 'roll_off', 'start', 'turn_start', 'roll', 'banter'])
  assert.deepEqual(kinds([...log, entry('play', 'player')]), [])
})
