import { Container, FillGradient, Graphics, Text, type DestroyOptions } from 'pixi.js'
import { ARENA_FONT, COLORS } from '@/components/game/combat/arena/palette'
import { duelStyle } from './arenaStyle'
import type { TalewyrdHeroData } from './types'

const BAR_REDRAW_EPS = 0.005

const PAD_X = 12
const BAR_H = 15

/** Hero status on the portrait tile: name, animated Vitality with ghost drain, Ember, cards, and Seals. */
export class TalewyrdHeroCrest extends Container {
  data: TalewyrdHeroData
  crestWidth: number
  crestHeight: number
  displayedVitality: number
  ghostVitality: number

  private readonly bg = new Graphics()
  private readonly bars = new Graphics()
  private readonly flash = new Graphics()
  private readonly nameText: Text
  private readonly vitText: Text
  private readonly metaText: Text
  private readonly sealsText: Text
  private bgGradient: FillGradient | null = null

  constructor(data: TalewyrdHeroData, width: number, height: number) {
    super()
    this.data = data
    this.crestWidth = width
    this.crestHeight = height
    this.displayedVitality = data.vitality
    this.ghostVitality = data.vitality
    this.interactiveChildren = false

    this.nameText = new Text({
      text: '',
      style: { fontFamily: ARENA_FONT, fontSize: 15, fill: COLORS.white, padding: 3 },
    })

    this.vitText = new Text({
      text: '',
      style: { fontFamily: ARENA_FONT, fontSize: 12, fill: COLORS.white, stroke: { color: COLORS.ink, width: 3 }, padding: 3 },
    })
    this.vitText.anchor.set(0.5)

    this.metaText = new Text({
      text: '',
      style: { fontFamily: ARENA_FONT, fontSize: 11, fill: COLORS.goldSoft, padding: 2 },
    })

    this.sealsText = new Text({
      text: '',
      style: { fontFamily: ARENA_FONT, fontSize: 10, fill: COLORS.attribute, padding: 2 },
    })
    this.sealsText.anchor.set(1, 0)

    this.flash.alpha = 0
    this.addChild(this.bg, this.bars, this.nameText, this.vitText, this.metaText, this.sealsText, this.flash)
    this.setData(data, true)
  }

  setData(data: TalewyrdHeroData, snapDisplayed = false): void {
    this.data = data
    if (snapDisplayed) {
      this.displayedVitality = data.vitality
      this.ghostVitality = data.vitality
    }
    this.draw()
  }

  setDisplayedVitality(val: number): void {
    const next = Math.max(0, Math.min(this.data.maxVitality, val))
    if (Math.abs(next - this.displayedVitality) < BAR_REDRAW_EPS) return
    this.displayedVitality = next
    this.drawBars()
  }

  setGhostVitality(val: number): void {
    const next = Math.max(0, Math.min(this.data.maxVitality, val))
    if (Math.abs(next - this.ghostVitality) < BAR_REDRAW_EPS) return
    this.ghostVitality = next
    this.drawBars()
  }

  resize(width: number, height: number): void {
    if (this.crestWidth === width && this.crestHeight === height) return
    this.crestWidth = width
    this.crestHeight = height
    this.draw()
  }

  flashColor(color: number): Graphics {
    this.flash
      .clear()
      .roundRect(-this.crestWidth / 2, -this.crestHeight / 2, this.crestWidth, this.crestHeight, duelStyle.radius)
      .fill({ color })
    this.flash.alpha = 0.65
    return this.flash
  }

  override destroy(options?: DestroyOptions): void {
    this.bgGradient?.destroy()
    this.bgGradient = null
    super.destroy(options)
  }

  private rebuildBgGradient(): FillGradient {
    this.bgGradient?.destroy()
    const edgeColor = this.data.side === 'player' ? duelStyle.playerEdge : duelStyle.enemyEdge
    this.bgGradient = new FillGradient({
      type: 'linear',
      start: { x: 0, y: 0 },
      end: { x: 1, y: 0 },
      colorStops: [
        { offset: 0, color: edgeColor },
        { offset: 0.5, color: COLORS.panel },
        { offset: 1, color: COLORS.panelLight },
      ],
    })
    return this.bgGradient
  }

  private draw(): void {
    const w = this.crestWidth
    const h = this.crestHeight
    const hw = w / 2
    const hh = h / 2
    const accent = this.data.side === 'player' ? COLORS.player : COLORS.enemy

    this.bg
      .clear()
      .roundRect(-hw, -hh, w, h, duelStyle.radius)
      .fill({ fill: this.rebuildBgGradient(), alpha: 0.8 })
      .stroke({ width: 1.5, color: accent, alpha: 0.68 })

    const leftX = -hw + PAD_X
    const rightX = hw - PAD_X
    this.sealsText.text = this.data.seals
      .map((s) => `${s.name}${s.remaining_turns ? ` (${s.remaining_turns}t)` : ''}`)
      .join(' · ')
    this.sealsText.position.set(rightX, -hh - 15)

    this.fitText(this.nameText, this.data.name, w - 2 * PAD_X)
    this.nameText.position.set(leftX, -hh + 6)

    this.metaText.text = `🔥 ${this.data.ember} Ember  ·  Hand ${this.data.handCount}  ·  Deck ${this.data.deckCount}`
    this.metaText.scale.set(Math.min(1, (w - 2 * PAD_X) / Math.max(1, this.metaText.width / this.metaText.scale.x)))
    this.metaText.position.set(leftX, -hh + 50)

    this.drawBars()
  }

  /** Shortens a text with an ellipsis until it fits. */
  private fitText(target: Text, value: string, maxWidth: number): void {
    target.text = value
    for (let length = value.length - 1; length > 4 && target.width > maxWidth; length -= 1) {
      target.text = `${value.slice(0, length).trimEnd()}…`
    }
  }

  private drawBars(): void {
    const leftX = -this.crestWidth / 2 + PAD_X
    const barW = this.crestWidth - 2 * PAD_X
    const barY = -this.crestHeight / 2 + 28
    const barH = BAR_H
    const maxV = Math.max(1, this.data.maxVitality)
    const ratio = Math.max(0, Math.min(1, this.displayedVitality / maxV))
    const ghostRatio = Math.max(ratio, Math.min(1, this.ghostVitality / maxV))

    this.bars.clear().roundRect(leftX, barY, barW, barH, 4).fill({ color: COLORS.ink })
    if (ghostRatio > ratio) {
      this.bars.roundRect(leftX, barY, barW * ghostRatio, barH, 4).fill({ color: COLORS.goldSoft })
    }
    if (ratio > 0) {
      this.bars
        .roundRect(leftX, barY, barW * ratio, barH, 4)
        .fill({ color: this.data.side === 'player' ? COLORS.hpGain : COLORS.hp })
    }

    this.vitText.text = `♥ ${Math.ceil(this.displayedVitality)} / ${this.data.maxVitality}`
    this.vitText.position.set(0, barY + barH / 2)
  }
}
