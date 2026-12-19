import { Container, FillGradient, Graphics, Text, type DestroyOptions } from 'pixi.js'
import { ARENA_FONT, COLORS } from '@/components/game/combat/arena/palette'
import type { TalewyrdHeroData } from './types'

const BAR_REDRAW_EPS = 0.005

/** PixiJS v8 hero bar showing name, animated Vitality with ghost drain, Ember, and Seals. */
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
      style: { fontFamily: ARENA_FONT, fontSize: 12, fill: COLORS.goldSoft, padding: 3 },
    })
    this.vitText.anchor.set(1, 0)

    this.metaText = new Text({
      text: '',
      style: { fontFamily: ARENA_FONT, fontSize: 11, fill: COLORS.passive, padding: 2 },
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
      .roundRect(-this.crestWidth / 2, -this.crestHeight / 2, this.crestWidth, this.crestHeight, 12)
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
    const edgeColor = this.data.side === 'player' ? 0x0f2523 : 0x26121b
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
    const padX = 14

    this.bg
      .clear()
      .roundRect(-hw, -hh, w, h, 12)
      .fill({ fill: this.rebuildBgGradient(), alpha: 0.88 })
      .stroke({ width: 1.5, color: accent, alpha: 0.68 })

    const leftX = -hw + padX
    const rightX = hw - padX
    const maxNameChars = Math.max(14, Math.floor((w - 110) / 8))
    this.nameText.text =
      this.data.name.length > maxNameChars ? `${this.data.name.slice(0, maxNameChars - 1)}…` : this.data.name
    this.nameText.position.set(leftX, -hh + 6)

    this.metaText.text = `🔥 ${this.data.ember} Ember   ·   Hand ${this.data.handCount}   ·   Deck ${this.data.deckCount}`
    this.metaText.position.set(leftX, hh - 17)

    this.sealsText.text = this.data.seals
      .map((s) => `${s.name}${s.remaining_turns ? ` (${s.remaining_turns}t)` : ''}`)
      .join(' · ')
    this.sealsText.position.set(rightX, hh - 17)

    this.drawBars()
  }

  private drawBars(): void {
    const w = this.crestWidth
    const h = this.crestHeight
    const hw = w / 2
    const hh = h / 2
    const padX = 14
    const leftX = -hw + padX
    const rightX = hw - padX
    const barW = Math.max(40, rightX - leftX)
    const barY = -2
    const barH = 9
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
    this.vitText.position.set(rightX, -hh + 7)
  }
}
