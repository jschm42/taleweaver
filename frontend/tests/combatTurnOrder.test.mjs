import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/components/game/combat/turnOrder.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const { playbackTurnOrder, settledTurnOrder } = await import(
  `data:text/javascript;base64,${Buffer.from(js).toString('base64')}`
)

const slots = (...ids) => ids.map((id) => ({ id, name: id, roll: 10, bonus: 0, total: 10 }))
const entry = (data) => ({ round: 1, type: 'log', text: '', data })

/** Round 1 is being played; the server already rolled round 2 without the beaten goblin. */
const combat = {
  active: true,
  round: 2,
  active_actor: 'PLAYER',
  turn_index: 1,
  initiative: slots('wolf', 'PLAYER'),
  party: [],
  log: [
    entry({ kind: 'initiative', round: 1, order: slots('PLAYER', 'goblin', 'wolf') }),
    entry({ kind: 'attack', actor: 'PLAYER', target: 'goblin' }),
    entry({ kind: 'defeat', entity: 'goblin' }),
    entry({ kind: 'attack', actor: 'wolf', target: 'PLAYER' }),
    entry({ kind: 'initiative', round: 2, order: slots('wolf', 'PLAYER') }),
  ],
}
const ids = (turn) => turn.order.map((slot) => slot.id)

test('a beaten enemy keeps its place until its knock-out has played', () => {
  const blow = playbackTurnOrder(combat, 2, true)
  assert.deepEqual(ids(blow), ['PLAYER', 'goblin', 'wolf'])
  assert.equal(blow.round, 1)
  assert.equal(blow.activeId, 'PLAYER')
  assert.ok(blow.leavingIds.has('goblin'))
  assert.ok(playbackTurnOrder(combat, 3, true).leavingIds.has('goblin'), 'while it plays')
  assert.ok(!playbackTurnOrder(combat, 4, true).leavingIds.has('goblin'), 'afterwards')
})

test('the acting combatant follows the entry being played', () => {
  const turn = playbackTurnOrder(combat, 4, true)
  assert.equal(turn.activeId, 'wolf')
  assert.equal(turn.turnIndex, 2)
})

test('the new order appears with its own roll', () => {
  const turn = playbackTurnOrder(combat, 5, true)
  assert.deepEqual(ids(turn), ['wolf', 'PLAYER'])
  assert.equal(turn.round, 2)
})

test('a companion stands until the blow that downs it has played', () => {
  const state = {
    ...combat,
    party: [{ id: 'wolf', downed: true }],
    log: [...combat.log, entry({ kind: 'attack', actor: 'orc', effects: [{ entity: 'wolf', stat: 'hp', delta: -5 }] })],
  }
  assert.ok(playbackTurnOrder(state, 5, false).leavingIds.has('wolf'))
  assert.ok(!playbackTurnOrder(state, 6, false).leavingIds.has('wolf'))
})

test('without playback the server state counts', () => {
  const turn = settledTurnOrder(combat)
  assert.deepEqual(ids(turn), ['wolf', 'PLAYER'])
  assert.equal(turn.activeId, 'PLAYER')
  assert.equal(settledTurnOrder({ ...combat, active: false }).activeId, null)
})
