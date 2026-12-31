import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const temps = []
after(() => temps.forEach((file) => { try { unlinkSync(file) } catch { /* best-effort cleanup */ } }))

async function load(path, name) {
  const source = readFileSync(new URL(path, import.meta.url), 'utf8')
  const js = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  const file = new URL(`./__temp_${name}.mjs`, import.meta.url)
  writeFileSync(file, js)
  temps.push(file)
  return import(file.href)
}

const { checkDetails, checkSum, checkTitle } = await load('../src/utils/checkLabels.ts', 'checkLabels')
const { parseDiceRoll } = await load('../src/components/game/immersive/dice/diceRolls.ts', 'checkDiceRolls')
const { withoutReactionRoll } = await load('../src/components/game/immersive/systemMessages.ts', 'checkSystemMessages')

const check = {
  stat: 'charisma', difficulty: 'very_hard', target: 28, attribute: 14, bonus: -2,
  bonuses: [{ label: 'Muddy boots', value: -2 }], chance: 25, narrow_chance: 15,
  roll: 12, total: 24, grade: 'failure', success: false,
}

test('an answer names attribute and level, the details name what counts', () => {
  assert.equal(checkTitle(check), 'Charisma 14 · very hard')
  assert.deepEqual(checkDetails(check), [
    '−2 Muddy boots', '15 % more at a price',
  ])
  assert.equal(checkSum(check), '12 + 14 − 2 = 24 vs 28')
})

test('the dice note reads the engine message of every grade', () => {
  const note = (die, label) => `**CHARISMA CHECK** (hard · 65%): Fool him\nRoll: ${die} + 14 + 2 (Papers +2) = **21** (vs 24) -> **${label}**`
  assert.deepEqual(
    [['CRITICAL SUCCESS', 20], ['SUCCESS', 12], ['NARROW SUCCESS', 5], ['FAILURE', 3], ['FUMBLE', 1]]
      .map(([label, die]) => parseDiceRoll(note(die, label)))
      .map((roll) => [roll.value, roll.outcome]),
    [[20, 'success'], [12, 'success'], [5, 'success'], [3, 'failure'], [1, 'failure']],
  )
})

test('the story hides the dice of an NPC reaction', () => {
  assert.equal(withoutReactionRoll('**Brom** reacts: dismissive.\n[2d6] 1 + 3 + 0 = 4'), '**Brom** reacts: dismissive.')
})
