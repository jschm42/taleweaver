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
const { dieAbilityOffers, hasMovesLeft, sacrificeOffers, stanceAction } = await import(file.href)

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

test('moves that differ only in their target are one offer', () => {
  const fighter = { uid: 'f1', card_id: 'SMITH', name: 'Smith' }
  const aimed = (kind, ability_index, target_path) => ({
    kind, fighter_uid: 'f1', ability_index, die_index: 0, target_side: 'opponent', target_path,
  })
  const abilities = [
    { trigger: 'ON_SACRIFICE', effect: 'DAMAGE', amount: 4, dice_cost: 2 },
    { trigger: 'ON_DIE_ASSIGNED', effect: 'DAMAGE', amount: 2, die_min: 4 },
  ]
  const duel = {
    match: { you: { paths: [null, fighter, null] }, card_catalog: { SMITH: { abilities } } },
    legal_actions: [
      ...[0, 2].map((path) => aimed('sacrifice_dice', 0, path)),
      ...[0, 2].map((path) => aimed('assign_die_ability', 1, path)),
    ],
  }
  const [sacrifice, ...others] = sacrificeOffers(duel)
  assert.equal(others.length, 0)
  assert.equal(sacrifice.diceCost, 2)
  assert.deepEqual(sacrifice.actions.map((action) => action.target_path), [0, 2])
  assert.deepEqual(dieAbilityOffers(duel, 0).map((offer) => offer.actions.length), [2])
  assert.deepEqual(dieAbilityOffers(duel, 1).map((offer) => offer.actions.length), [0])
})
