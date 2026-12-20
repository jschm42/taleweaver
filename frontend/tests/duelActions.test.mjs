import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const file = new URL('./__temp_duelActions.mjs', import.meta.url)
const source = readFileSync(new URL('../src/utils/duelActions.ts', import.meta.url), 'utf8').replace(
  /import \{ describeAbility \} from .*/,
  "const describeAbility = () => ''",
)
writeFileSync(
  file,
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText,
)
after(() => unlinkSync(file))
const { fighterAbilities, fightersWithAbility, hasMovesLeft, stanceAction } = await import(file.href)

const kinds = (...names) => names.map((kind) => ({ kind }))

test('rerolls and trades alone do not keep a turn going', () => {
  assert.equal(hasMovesLeft([]), false)
  assert.equal(hasMovesLeft(kinds('end_turn', 'concede', 'reroll_die', 'trade_die_ember')), false)
})

test('a fighter that could still block does not keep a turn going', () => {
  assert.equal(hasMovesLeft(kinds('end_turn', 'block', 'stop_block')), false)
})

test('the stance action of a path is what the server offers there', () => {
  const actions = [{ kind: 'assign_die_attack', path: 0 }, { kind: 'block', path: 0 }, { kind: 'stop_block', path: 2 }]
  assert.equal(stanceAction(actions, 0).kind, 'block')
  assert.equal(stanceAction(actions, 1), null)
  assert.equal(stanceAction(actions, 2).kind, 'stop_block')
})

test('a playable card, an attack, an ability or a sacrifice does', () => {
  for (const kind of ['play_card', 'assign_die_attack', 'assign_die_ability', 'sacrifice_dice']) {
    assert.equal(hasMovesLeft(kinds('end_turn', kind)), true, kind)
  }
})

function smithDuel(legal_actions) {
  const abilities = [
    { trigger: 'ON_SACRIFICE', effect: 'DAMAGE', amount: 4, dice_cost: 2 },
    { trigger: 'ON_DIE_ASSIGNED', effect: 'DAMAGE', amount: 2, die_min: 4 },
    { trigger: 'ON_FALL', effect: 'DRAW', amount: 1 },
  ]
  const fighter = { uid: 'f1', card_id: 'SMITH', name: 'Smith' }
  const rolled_dice = [{ assigned_to: null }, { assigned_to: 'ember' }, { assigned_to: null }, { assigned_to: null }]
  return { match: { you: { paths: [null, fighter, null], rolled_dice }, card_catalog: { SMITH: { abilities } } }, legal_actions }
}
const aimed = (kind, ability_index, target_path, fields = {}) => ({
  kind, fighter_uid: 'f1', ability_index, target_side: 'opponent', target_path, ...fields,
})

test('the panel lists every ability with the dice that can pay for it', () => {
  const duel = smithDuel([
    ...[0, 2].map((path) => aimed('sacrifice_dice', 0, path, { dice: [0, 2] })),
    ...[2, 3].flatMap((die_index) => [0, 2].map((path) => aimed('assign_die_ability', 1, path, { die_index }))),
  ])
  const [sacrifice, die, passive] = fighterAbilities(duel, 'f1')
  assert.deepEqual([sacrifice.diceCost, sacrifice.diceOptions, sacrifice.actions.length], [2, [0, 2, 3], 2])
  assert.deepEqual([die.diceCost, die.diceOptions, die.actions.length], [1, [2, 3], 4])
  assert.deepEqual([passive.activatable, passive.diceCost, passive.actions.length], [false, 0, 0])
  assert.deepEqual(fightersWithAbility(duel.legal_actions), ['f1'])
})

test('an ability the server does not offer is listed but not usable', () => {
  const duel = smithDuel([{ kind: 'assign_die_attack', path: 1, die_index: 0 }])
  assert.deepEqual(fighterAbilities(duel, 'f1').map((item) => [item.activatable, item.actions.length]), [[true, 0], [true, 0], [false, 0]])
  assert.deepEqual(fightersWithAbility(duel.legal_actions), [])
})
