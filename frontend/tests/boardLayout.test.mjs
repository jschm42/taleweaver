import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs'
import ts from 'typescript'

const file = new URL('./__temp_boardLayout.mjs', import.meta.url)
const source = readFileSync(new URL('../src/components/portal/cards/arena/boardLayout.ts', import.meta.url), 'utf8')
writeFileSync(
  file,
  ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText,
)
after(() => unlinkSync(file))
const { boardLayout, pileCorners } = await import(file.href)

const overlaps = (a, b) => Math.abs(a.x - b.x) < (a.w + b.w) / 2 && Math.abs(a.y - b.y) < (a.h + b.h) / 2
const inside = (box, w, h) =>
  box.x - box.w / 2 >= 0 && box.x + box.w / 2 <= w && box.y - box.h / 2 >= 0 && box.y + box.h / 2 <= h

// Arena sizes measured at 1280, 1600 and 768 px window width, plus a large screen.
for (const [w, h] of [[902, 373], [1222, 473], [390, 561], [1900, 900]]) {
  test(`cards and hero status keep apart at ${w}x${h}`, () => {
    const l = boardLayout(w, h)
    const cards = ['opponent', 'player'].flatMap((side) => l.columns.map((x) => ({ x, y: l.rows[side], ...l.card })))
    const boxes = [...cards, l.crest.opponent, l.crest.player, l.dice.opponent, l.dice.player, l.seals.opponent, l.seals.player]
    for (const [i, box] of boxes.entries()) {
      assert.ok(inside(box, w, h), `box ${i} leaves the board`)
      for (const other of boxes.slice(i + 1)) assert.ok(!overlaps(box, other), `box ${i} is covered`)
    }
  })
}

test('both heroes stand on the left, the opponent above the player', () => {
  for (const [w, h] of [[902, 420], [390, 561], [1900, 900]]) {
    const { crest, portrait, columns, card } = boardLayout(w, h)
    assert.ok(crest.opponent.y < crest.player.y)
    assert.ok(crest.opponent.x < w * 0.7 && crest.player.x === crest.opponent.x)
    if (w < 800) continue
    const { dice } = boardLayout(w, h)
    assert.ok(dice.opponent.x > portrait.w && dice.player.x > portrait.w, 'dice stand right of the portraits')
    assert.deepEqual([dice.opponent.w, dice.opponent.h], [dice.player.w, dice.player.h])
    assert.ok(portrait.h * 2 <= h, 'the portraits overlap')
    assert.ok(columns[0] - card.w / 2 >= portrait.w, 'a card covers the portraits')
  }
})

test('the seal slots are a column right of the paths, or of the status on narrow boards', () => {
  for (const [w, h] of [[902, 373], [902, 555], [1222, 473], [390, 561], [1900, 900]]) {
    const { seals, rows, columns, card, crest } = boardLayout(w, h)
    for (const side of ['opponent', 'player']) {
      const box = seals[side]
      const left = w < 800 ? crest[side].x + crest[side].w / 2 : columns[2] + card.w / 2
      assert.ok(box.x - box.w / 2 >= left, `${side} at ${w}x${h}`)
      if (w >= 800) assert.deepEqual([box.y, box.h], [rows[side], card.h])
      assert.ok(box.w >= 34 && box.h / 3 >= 34, `slots of ${side} are too small at ${w}x${h}`)
    }
  }
})

test('cards grow with the board', () => {
  assert.ok(boardLayout(902, 373).card.h >= 160)
  assert.ok(boardLayout(1222, 473).card.h >= 210)
})

test('each pile starts in the upper left corner of its own portrait', () => {
  const { portrait } = boardLayout(902, 373)
  const { opponent, player } = pileCorners({ portrait }, 373)
  assert.ok(opponent.y < portrait.h)
  assert.ok(player.y >= 373 - portrait.h && player.y < 373)
  assert.ok(opponent.x < portrait.w && player.x < portrait.w)
})

test('a small phone screen still holds all six cards between the hero strips', () => {
  const [w, h] = [344, 410]
  const layout = boardLayout(w, h)
  assert.ok(layout.rows.opponent - layout.card.h / 2 >= layout.portrait.h)
  assert.ok(layout.rows.player + layout.card.h / 2 <= h - layout.portrait.h)
})
