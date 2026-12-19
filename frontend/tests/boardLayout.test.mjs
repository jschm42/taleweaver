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
const { boardLayout } = await import(file.href)

const overlaps = (a, b) => Math.abs(a.x - b.x) < (a.w + b.w) / 2 && Math.abs(a.y - b.y) < (a.h + b.h) / 2
const inside = (box, w, h) =>
  box.x - box.w / 2 >= 0 && box.x + box.w / 2 <= w && box.y - box.h / 2 >= 0 && box.y + box.h / 2 <= h

// Arena sizes measured at 1280, 1600 and 768 px window width, plus a large screen.
for (const [w, h] of [[902, 373], [1222, 473], [390, 561], [1900, 900]]) {
  test(`cards and hero status keep apart at ${w}x${h}`, () => {
    const l = boardLayout(w, h)
    const cards = ['opponent', 'player'].flatMap((side) => l.columns.map((x) => ({ x, y: l.rows[side], ...l.card })))
    const boxes = [...cards, l.crest.opponent, l.crest.player]
    for (const [i, box] of boxes.entries()) {
      assert.ok(inside(box, w, h), `box ${i} leaves the board`)
      for (const other of boxes.slice(i + 1)) assert.ok(!overlaps(box, other), `box ${i} is covered`)
    }
  })
}

test('cards grow with the board', () => {
  assert.ok(boardLayout(902, 373).card.h >= 160)
  assert.ok(boardLayout(1222, 473).card.h >= 210)
})
