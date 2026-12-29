import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const files = []

async function load(name, replace = (code) => code) {
  const source = readFileSync(new URL(`../src/utils/${name}.ts`, import.meta.url), 'utf8')
  const js = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  const file = new URL(`./__temp_walkthrough_${name}.mjs`, import.meta.url)
  writeFileSync(file, replace(js))
  files.push(file)
  return import(file.href)
}

const refs = await load('entityRefs')
const { walkthroughParts } = await load('walkthroughText', (code) =>
  code.replace("'./entityRefs'", "'./__temp_walkthrough_entityRefs.mjs'"),
)
after(() => files.forEach((file) => unlinkSync(file)))

refs.registerEntityNames({
  EVELYN_VALE: 'Evelyn Vale',
  SARGE: 'Sarge',
  SARGE_COLLAR: "Sarge's Collar",
  FRIDGE: 'Refrigerator',
  KITCHEN: 'Kitchen',
  DAD: 'Dad',
  CRASH_POD: 'Crashed Escape Pod',
})

const collar = { id: 'SARGE_COLLAR', name: "Sarge's Collar" }
const items = new Map([['SARGE_COLLAR', collar]])
const shown = (text) =>
  walkthroughParts(text, items).map((part) => (part.type === 'item' ? part.label : part.text)).join('')

test('every kind of reference is shown by name', () => {
  assert.equal(
    shown('Talk to @EVELYN_VALE. Take @##SARGE_COLLAR and recruit @SARGE with ##SARGE_COLLAR.'),
    "Talk to Evelyn Vale. Take Sarge's Collar and recruit Sarge with Sarge's Collar.",
  )
  assert.equal(shown('Leave CRASH_POD with DAD.'), 'Leave Crashed Escape Pod with Dad.')
  assert.equal(shown('[[ITEM:FRIDGE|the fridge]] is open'), 'the fridge is open')
})

test('unknown ids become readable words', () => {
  assert.equal(shown('Show @##PAWN_TICKET to @SOLLY in BACK_ALLEY.'), 'Show Pawn Ticket to Solly in Back Alley.')
})

test('an id in brackets behind the name is dropped', () => {
  assert.equal(shown('In the Kitchen (KITCHEN), open the Refrigerator (##FRIDGE).'), 'In the Kitchen, open the Refrigerator.')
  assert.equal(shown('Give it to him (DAD).'), 'Give it to him (Dad).')
})

test('codes, passwords and normal capitals stay', () => {
  for (const text of ["Say 'OPEN_SESAME'.", 'The code is 0417.', 'Tune the TV to +35 HP.', 'Mail me@EXAMPLE.org']) {
    assert.equal(shown(text), text)
  }
})

test('items of the scene stay hoverable', () => {
  assert.deepEqual(walkthroughParts('Take @##SARGE_COLLAR now', items), [
    { type: 'text', text: 'Take ' },
    { type: 'item', item: collar, label: "Sarge's Collar" },
    { type: 'text', text: ' now' },
  ])
})

test('the shared helpers resolve @ references in all in-game texts', () => {
  assert.equal(refs.resolveEntityRefsText('Ask @EVELYN_VALE about @##FRIDGE'), 'Ask Evelyn Vale about Refrigerator')
  assert.equal(refs.formatEntityRefs('@SARGE'), '<span class="object-id-tag">Sarge</span>')
  assert.equal(refs.resolveEntityRefsText('me@EXAMPLE.org, @bob'), 'me@EXAMPLE.org, @bob')
})
