import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const file = new URL('./__temp_duelMoves.mjs', import.meta.url)
writeFileSync(
  file,
  ts.transpileModule(readFileSync(new URL('../src/utils/duelMoves.ts', import.meta.url), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText,
)
after(() => unlinkSync(file))
const { cardMove, isImmediate, moveAction, movePlaces, moveStep, playableCards, moveSeals, toggleMoveDie, withSeal } = await import(file.href)

const play = (fields = {}) => ({ kind: 'play_card', hand_index: 0, path: null, target_path: null, ...fields })

test('a card without any choice is played at once', () => {
  const move = cardMove([play()], 0, 'Kindle')
  assert.equal(isImmediate(move), true)
  assert.equal(moveAction(move).hand_index, 0)
})

test('a card that cannot be played makes no move', () => {
  assert.equal(cardMove([play({ hand_index: 1 }), { kind: 'end_turn' }], 0, 'Kindle'), null)
  assert.deepEqual(playableCards([play({ hand_index: 1 }), play({ hand_index: 1, path: 2 }), { kind: 'end_turn' }]), [1])
})

test('a trick with several possible targets hits the chosen one', () => {
  const move = cardMove(
    [0, 2].map((path) => play({ target_side: 'opponent', target_path: path })),
    0,
    'Spark Bolt',
  )
  assert.equal(isImmediate(move), false)
  assert.equal(moveStep(move), 'target')
  assert.deepEqual(movePlaces(move), [{ side: 'opponent', path: 0 }, { side: 'opponent', path: 2 }])
  assert.equal(moveAction(move, { side: 'opponent', path: 2 }).target_path, 2)
  assert.equal(moveAction(move, { side: 'player', path: 2 }), null)
})

test('a fighter asks for its path first, then for the target', () => {
  const move = cardMove(
    [0, 1].flatMap((path) => [0, 1].map((target) => play({ path, target_side: 'player', target_path: target }))),
    0,
    'Mender',
  )
  assert.equal(moveStep(move), 'path')
  assert.deepEqual(movePlaces(move).map((place) => place.path), [0, 1])
  const placed = { ...move, path: 1 }
  assert.equal(moveStep(placed), 'target')
  const action = moveAction(placed, { side: 'player', path: 0 })
  assert.deepEqual([action.path, action.target_path], [1, 0])
})

test('with all slots taken a seal asks which one it replaces, then for its target', () => {
  const move = cardMove(
    ['s1', 's2'].flatMap((uid) => [0, 2].map((path) => play({ replace_uid: uid, target_side: 'player', target_path: path }))),
    0,
    'Seal',
  )
  assert.equal(isImmediate(move), false)
  assert.equal(moveStep(move), 'replace')
  assert.deepEqual(movePlaces(move), [])
  assert.deepEqual(moveSeals(move), [{ side: 'player', uid: 's1' }, { side: 'player', uid: 's2' }])
  const placed = withSeal(move, { side: 'player', uid: 's2' })
  assert.equal(moveStep(placed), 'target')
  const action = moveAction(placed, { side: 'player', path: 2 })
  assert.deepEqual([action.replace_uid, action.target_path], ['s2', 2])
  const plain = cardMove([play({ replace_uid: 's1' })], 0, 'Seal')
  assert.equal(isImmediate(plain), false)
  assert.equal(moveStep({ ...plain, replaceUid: 's1' }), 'confirm')
})

test('a fighter that breaks a seal asks for its path, then for the enemy seal', () => {
  const move = cardMove(
    [0, 1].flatMap((path) => ['e1', 'e2'].map((uid) => play({ path, target_seal: uid }))),
    0,
    'Wax Thief',
  )
  assert.equal(moveStep(move), 'path')
  const placed = { ...move, path: 1 }
  assert.equal(moveStep(placed), 'break')
  assert.deepEqual(moveSeals(placed), [{ side: 'opponent', uid: 'e1' }, { side: 'opponent', uid: 'e2' }])
  const chosen = withSeal(placed, { side: 'opponent', uid: 'e2' })
  assert.equal(moveStep(chosen), 'confirm')
  const action = moveAction(chosen)
  assert.deepEqual([action.path, action.target_seal], [1, 'e2'])
})

test('a dice price starts with the cheapest dice and takes others instead', () => {
  let move = cardMove([play({ dice: [2, 0], dice_options: [2, 0, 1] })], 0, 'Comet Fall')
  assert.equal(isImmediate(move), false)
  assert.equal(moveStep(move), 'confirm')
  move = toggleMoveDie(move, 1)
  assert.deepEqual(move.picked, [0, 1])
  assert.deepEqual(toggleMoveDie(move, 3).picked, [0, 1])
  const action = moveAction(move)
  assert.deepEqual(action.dice, [0, 1])
  assert.equal('dice_options' in action, false)
  move = toggleMoveDie(move, 1)
  assert.equal(moveStep(move), 'dice')
  assert.equal(moveAction(move), null)
})

test('a die ability asks for a fitting die, then only for the targets of that die', () => {
  const ability = (die_index, target_path) => ({
    kind: 'assign_die_ability', fighter_uid: 'f1', ability_index: 0, die_index, target_side: 'opponent', target_path,
  })
  let move = {
    ...cardMove([play()], 0, 'Smith'),
    candidates: [ability(1, 0), ability(1, 2), ability(2, 2)],
    diceCount: 1,
    diceOptions: [1, 2],
    picked: [],
  }
  assert.equal(moveStep(move), 'dice')
  assert.deepEqual(toggleMoveDie(move, 0).picked, [])
  move = toggleMoveDie(move, 2)
  assert.equal(moveStep(move), 'target')
  assert.deepEqual(movePlaces(move), [{ side: 'opponent', path: 2 }])
  move = toggleMoveDie(move, 1)
  const action = moveAction(move, { side: 'opponent', path: 0 })
  assert.equal(action.die_index, 1)
  assert.equal('dice' in action, false)
})
