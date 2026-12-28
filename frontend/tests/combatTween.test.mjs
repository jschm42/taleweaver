import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/components/game/combat/arena/tween.ts', import.meta.url), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const { Tweener } = await import(`data:text/javascript;base64,${Buffer.from(js).toString('base64')}`)

function setup() {
  let tick
  const ticker = { add: (fn, context) => { tick = fn.bind(context) }, remove: () => undefined }
  return { tween: new Tweener(ticker), advance: (deltaMS) => tick({ deltaMS }) }
}

test('a card destroyed while it moves is left alone', async () => {
  const { tween, advance } = setup()
  const card = { x: 0, destroyed: false }
  const move = tween.to(card, { x: 100 }, 100)
  advance(50)
  const reached = card.x
  assert.ok(reached > 0)
  card.destroyed = true
  advance(50)
  await move
  assert.equal(card.x, reached)
})

test('skipThrough completes the whole sequence, not only the running step', async () => {
  const { tween, advance } = setup()
  const card = { x: 0, y: 0 }
  const sequence = (async () => {
    await tween.to(card, { x: 10 }, 100)
    await tween.wait(5000)
    await tween.to(card, { y: 20 }, 100)
  })()
  advance(10)
  await tween.skipThrough(sequence)
  assert.deepEqual(card, { x: 10, y: 20 })

  // Later animations play normally again.
  const next = tween.to(card, { x: 0 }, 100)
  assert.equal(card.x, 10)
  advance(100)
  await next
  assert.equal(card.x, 0)
})

test('skipThrough plays normally again after a failed sequence', async () => {
  const { tween } = setup()
  await assert.rejects(tween.skipThrough(Promise.reject(new Error('gone'))))
  const card = { x: 0 }
  void tween.to(card, { x: 5 }, 100)
  assert.equal(card.x, 0)
})
