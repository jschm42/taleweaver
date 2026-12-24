import {
  Assets,
  BlurFilter,
  Container,
  FillGradient,
  Graphics,
  Rectangle,
  Sprite,
  Text,
  type DestroyOptions,
  type Texture,
} from 'pixi.js'
import { ARENA_FONT, COLORS } from '@/components/game/combat/arena/palette'
import { duelStyle } from './arenaStyle'
import { formatShortKeyword, type TalewyrdFighterData } from './types'

const BAR_REDRAW_EPS = 0.005
/** Card height the text sizes are designed for; larger cards scale them up. */
const BASE_HEIGHT = 125

const RARITY_FRAME: Record<
  TalewyrdFighterData['rarity'],
  { color: number | null; width: number; innerColor?: number; innerAlpha?: number }
> = {
  COMMON: { color: null, width: 2 },
  UNCOMMON: { color: 0x38bdf8, width: 2.5 },
  RARE: { color: 0xa78bfa, width: 3, innerColor: 0xc4b5fd, innerAlpha: 0.55 },
  LEGENDARY: { color: 0xfbbf24, width: 3, innerColor: 0xfde68a, innerAlpha: 0.78 },
}

/** Own accent of usable abilities; gold already means attack and target. */
const ABILITY_COLOR = 0xe879f9

/** PixiJS v8 playing-card widget representing a Fighter standing on one of the three paths. */
export class TalewyrdFighterCard extends Container {
  data: TalewyrdFighterData
  cardWidth: number
  cardHeight: number
  displayedEndurance: number
  ghostEndurance: number
  gone = false
  home = { x: 0, y: 0, scale: 1, alpha: 1 }

  private readonly glow = new Graphics()
  private readonly frame = new Graphics()
  private readonly artBg = new Graphics()
  private readonly artMask = new Graphics()
  private readonly artFade = new Graphics()
  private readonly innerBorder = new Graphics()
  private readonly flash = new Graphics()
  private readonly bars = new Graphics()
  private readonly dieBadgeBg = new Graphics()
  private readonly abilityBadge = new Graphics()
  private readonly placeholder: Text
  private readonly nameText: Text
  private readonly keywordText: Text
  private readonly mightText: Text
  private readonly enduranceText: Text
  private readonly dieBadgeText: Text
  private artSprite: Sprite | null = null
  private artUrl: string | null = null
  private frameGradient: FillGradient | null = null
  private artFadeGradient: FillGradient | null = null

  constructor(data: TalewyrdFighterData, width: number, height: number) {
    super()
    this.data = data
    this.cardWidth = width
    this.cardHeight = height
    this.displayedEndurance = data.endurance
    this.ghostEndurance = data.endurance
    this.interactiveChildren = false

    const accent = data.side === 'player' ? COLORS.player : COLORS.enemy
    this.placeholder = new Text({
      text: '⚔',
      style: { fontFamily: ARENA_FONT, fontSize: 32, fill: accent, padding: 4 },
    })
    this.placeholder.anchor.set(0.5)

    this.nameText = new Text({
      text: '',
      style: {
        fontFamily: ARENA_FONT,
        fontSize: 13,
        fill: COLORS.white,
        stroke: { color: COLORS.ink, width: 3 },
        padding: 3,
      },
    })
    this.nameText.anchor.set(0.5, 0)

    this.keywordText = new Text({
      text: '',
      style: { fontFamily: ARENA_FONT, fontSize: 10, fill: COLORS.mana, padding: 2 },
    })
    this.keywordText.anchor.set(0.5, 0)

    this.mightText = new Text({
      text: '',
      style: {
        fontFamily: ARENA_FONT,
        fontSize: 14,
        fill: COLORS.gold,
        stroke: { color: COLORS.ink, width: 3 },
        padding: 4,
      },
    })
    this.mightText.anchor.set(0, 0.5)

    this.enduranceText = new Text({
      text: '',
      style: {
        fontFamily: ARENA_FONT,
        fontSize: 14,
        fill: COLORS.white,
        stroke: { color: COLORS.ink, width: 3 },
        padding: 4,
      },
    })
    this.enduranceText.anchor.set(1, 0.5)

    this.dieBadgeText = new Text({
      text: '',
      style: { fontFamily: ARENA_FONT, fontSize: 11, fill: COLORS.ink, padding: 4 },
    })
    this.dieBadgeText.anchor.set(0.5)

    this.glow.filters = [
      new BlurFilter({
        strength: 8,
        quality: 2,
        resolution: 'inherit',
        padding: 12,
        blendMode: 'add',
      }),
    ]
    this.artMask.visible = false
    this.flash.alpha = 0

    this.addChild(
      this.glow,
      this.frame,
      this.artBg,
      this.placeholder,
      this.artMask,
      this.artFade,
      this.innerBorder,
      this.bars,
      this.nameText,
      this.keywordText,
      this.mightText,
      this.enduranceText,
      this.dieBadgeBg,
      this.dieBadgeText,
      this.abilityBadge,
      this.flash,
    )

    this.setData(data, true)
  }

  /** Domain fighter identifier (avoids colliding with PixiJS Container.uid: number). */
  get fighterUid(): string {
    return this.data.uid
  }

  setData(data: TalewyrdFighterData, snapDisplayed = false): void {
    this.data = data
    if (snapDisplayed) {
      this.displayedEndurance = data.endurance
      this.ghostEndurance = data.endurance
    }
    if (data.imageUrl !== this.artUrl) {
      this.artUrl = data.imageUrl
      void this.loadArt(data.imageUrl)
    }
    this.draw()
  }

  setDisplayedEndurance(value: number): void {
    const next = Math.max(0, Math.min(this.data.maxEndurance, value))
    if (Math.abs(next - this.displayedEndurance) < BAR_REDRAW_EPS) return
    this.displayedEndurance = next
    this.drawBarsAndStats()
  }

  setGhostEndurance(value: number): void {
    const next = Math.max(0, Math.min(this.data.maxEndurance, value))
    if (Math.abs(next - this.ghostEndurance) < BAR_REDRAW_EPS) return
    this.ghostEndurance = next
    this.drawBarsAndStats()
  }

  resize(width: number, height: number): void {
    if (this.cardWidth === width && this.cardHeight === height) return
    this.cardWidth = width
    this.cardHeight = height
    this.draw()
  }

  flashColor(color: number): Graphics {
    const hw = this.cardWidth / 2
    const hh = this.cardHeight / 2
    this.flash.clear().roundRect(-hw, -hh, this.cardWidth, this.cardHeight, duelStyle.radius).fill({ color })
    this.flash.alpha = 0.85
    return this.flash
  }

  pulse(phase: number): void {
    if (this.data.isDieTarget) {
      this.glow.alpha = 0.52 + Math.sin(phase * 1.4) * 0.24
    } else if (this.data.hasAbility) {
      const wave = Math.sin(phase * 1.2)
      this.glow.alpha = 0.72 + wave * 0.28
      this.abilityBadge.scale.set(1.06 + wave * 0.12)
    } else if (this.data.attackDieBonus !== null) {
      this.glow.alpha = 0.36 + Math.sin(phase) * 0.16
    } else if (this.data.rarity === 'LEGENDARY') {
      this.glow.alpha = 0.24
    } else {
      this.glow.alpha = 0.12
    }
  }

  override destroy(options?: DestroyOptions): void {
    this.glow.filters = null
    this.frameGradient?.destroy()
    this.frameGradient = null
    this.artFadeGradient?.destroy()
    this.artFadeGradient = null
    if (this.artSprite) {
      this.artSprite.mask = null
      this.artSprite.destroy()
      this.artSprite = null
    }
    this.artMask.visible = false
    super.destroy(options)
  }

  private async loadArt(url: string | null): Promise<void> {
    if (this.artSprite) {
      this.artSprite.mask = null
      this.removeChild(this.artSprite)
      // Preserve Assets-cached texture; destroy only the Sprite node.
      this.artSprite.destroy()
      this.artSprite = null
    }
    this.artMask.visible = false
    if (!url) {
      this.placeholder.visible = true
      return
    }
    try {
      const texture = await Assets.load<Texture>({ src: url, parser: 'texture' })
      if (this.destroyed || this.artUrl !== url || !texture) return
      const sprite = new Sprite(texture)
      this.artMask.visible = true
      sprite.mask = this.artMask
      this.artSprite = sprite
      this.addChildAt(sprite, this.getChildIndex(this.artMask))
      this.placeholder.visible = false
      this.fitArt()
    } catch (err) {
      console.warn('Talewyrd card art load failed', url, err)
      this.artMask.visible = false
      this.placeholder.visible = true
    }
  }

  private fitArt(): void {
    if (!this.artSprite) return
    const aw = Math.max(10, this.cardWidth - 4)
    const ah = Math.max(10, this.cardHeight - 4)
    const tex = this.artSprite.texture
    const scale = Math.max(aw / Math.max(1, tex.width), ah / Math.max(1, tex.height))
    this.artSprite.scale.set(scale)
    this.artSprite.anchor.set(0.5, 0.35)
    this.artSprite.position.set(0, -this.cardHeight / 2 + ah * 0.35 + 2)
  }

  private rebuildArtFadeGradient(): FillGradient {
    this.artFadeGradient?.destroy()
    this.artFadeGradient = new FillGradient({
      type: 'linear',
      start: { x: 0, y: 0 },
      end: { x: 0, y: 1 },
      colorStops: [
        { offset: 0, color: 'rgba(10, 15, 28, 0)' },
        { offset: 0.42, color: 'rgba(10, 15, 28, 0.72)' },
        { offset: 1, color: 'rgba(10, 15, 28, 0.96)' },
      ],
    })
    return this.artFadeGradient
  }

  private rebuildFrameGradient(): FillGradient {
    this.frameGradient?.destroy()
    const bottomTint = this.data.side === 'player' ? duelStyle.playerEdge : duelStyle.enemyEdge
    this.frameGradient = new FillGradient({
      type: 'linear',
      start: { x: 0, y: 0 },
      end: { x: 0, y: 1 },
      colorStops: [
        { offset: 0, color: COLORS.panelLight },
        { offset: 1, color: bottomTint },
      ],
    })
    return this.frameGradient
  }

  private get textScale(): number {
    return Math.max(1, Math.min(1.5, this.cardHeight / BASE_HEIGHT))
  }

  private applyTextScale(): void {
    const k = this.textScale
    const sizes: [Text, number][] = [
      [this.placeholder, 32],
      [this.nameText, 13],
      [this.keywordText, 10],
      [this.mightText, 14],
      [this.enduranceText, 14],
      [this.dieBadgeText, 11],
    ]
    for (const [text, size] of sizes) text.style.fontSize = Math.round(size * k)
  }

  private draw(): void {
    this.applyTextScale()
    const k = this.textScale
    const w = this.cardWidth
    const h = this.cardHeight
    const hw = w / 2
    const hh = h / 2
    const sideColor = this.data.side === 'player' ? COLORS.player : COLORS.enemy
    const rarityStyle = RARITY_FRAME[this.data.rarity]
    const { isDieTarget, hasAbility, attackDieBonus } = this.data
    const cardColor = rarityStyle.color ?? sideColor
    const abilityColor = hasAbility ? ABILITY_COLOR : null
    const frameColor = isDieTarget ? COLORS.gold : (abilityColor ?? cardColor)
    const frameWidth = isDieTarget || hasAbility ? 3.5 : rarityStyle.width
    const restingGlow = attackDieBonus !== null ? COLORS.gold : cardColor
    const glowColor = isDieTarget ? COLORS.gold : (abilityColor ?? restingGlow)
    const glowSize = hasAbility ? 8 : 3

    this.hitArea = new Rectangle(-hw, -hh, w, h)
    this.glow.clear().roundRect(-hw - glowSize, -hh - glowSize, w + glowSize * 2, h + glowSize * 2, duelStyle.radius + glowSize).fill({ color: glowColor })

    const gradient = this.rebuildFrameGradient()
    this.frame
      .clear()
      .roundRect(-hw, -hh, w, h, duelStyle.radius)
      .fill(gradient)
      .stroke({ width: frameWidth, color: frameColor })

    this.innerBorder.clear()
    if (rarityStyle.innerColor !== undefined) {
      const inset = 5
      this.innerBorder
        .roundRect(-hw + inset, -hh + inset, w - inset * 2, h - inset * 2, Math.max(0, duelStyle.radius - 3))
        .stroke({ width: 1, color: rarityStyle.innerColor, alpha: rarityStyle.innerAlpha ?? 0.6 })
    }

    const innerW = w - 4
    const innerH = h - 4
    this.artBg.clear().roundRect(-innerW / 2, -innerH / 2, innerW, innerH, Math.max(0, duelStyle.radius - 2)).fill({ color: COLORS.ink, alpha: 0.7 })
    this.artMask.clear().roundRect(-innerW / 2, -innerH / 2, innerW, innerH, Math.max(0, duelStyle.radius - 2)).fill({ color: COLORS.white })
    const fadeH = innerH * 0.62
    this.artFade
      .clear()
      .roundRect(-innerW / 2, hh - 2 - fadeH, innerW, fadeH, Math.max(0, duelStyle.radius - 2))
      .fill(this.rebuildArtFadeGradient())
    this.placeholder.position.set(0, -hh + innerH * 0.36)
    this.fitArt()

    const { name } = this.data
    this.nameText.text = name.length > 24 ? `${name.slice(0, 23)}…` : name
    this.nameText.scale.set(1)
    this.nameText.scale.set(Math.min(1, (w - 16) / Math.max(1, this.nameText.width)))
    this.nameText.position.set(0, hh - 64 * k)

    this.keywordText.text = this.data.keywords.slice(0, 2).map(formatShortKeyword).join(' · ')
    this.keywordText.position.set(0, hh - 46 * k)

    this.drawBarsAndStats()
    this.drawDieBadge()
    this.drawAbilityBadge()
  }

  private drawBarsAndStats(): void {
    const w = this.cardWidth
    const h = this.cardHeight
    const hw = w / 2
    const hh = h / 2
    const k = this.textScale
    const pad = 8
    const barW = w - pad * 2
    const barH = Math.round(7 * k)
    const barY = hh - 30 * k
    const maxEnd = Math.max(1, this.data.maxEndurance)
    const endRatio = Math.max(0, Math.min(1, this.displayedEndurance / maxEnd))
    const ghostRatio = Math.max(endRatio, Math.min(1, this.ghostEndurance / maxEnd))

    this.bars.clear().roundRect(-hw + pad, barY, barW, barH, 3).fill({ color: COLORS.ink })
    if (ghostRatio > endRatio) {
      this.bars.roundRect(-hw + pad, barY, barW * ghostRatio, barH, 3).fill({ color: COLORS.goldSoft })
    }
    if (endRatio > 0) {
      this.bars
        .roundRect(-hw + pad, barY, barW * endRatio, barH, 3)
        .fill({ color: endRatio <= 0.35 ? COLORS.hp : COLORS.mana })
    }

    // An attack die is part of the damage that will land, so the Might shows it while assigned.
    const dieBonus = this.data.attackDieBonus ?? 0
    const totalMight = this.data.might + this.data.mightBonus + dieBonus
    this.mightText.text = `⚔ ${totalMight}`
    this.mightText.style.fill = this.data.mightBonus > 0 || dieBonus > 0 ? COLORS.hpGain : COLORS.gold
    this.mightText.position.set(-hw + pad, hh - 12 * k)

    this.enduranceText.text = `🛡 ${Math.ceil(this.displayedEndurance)}`
    this.enduranceText.position.set(hw - pad, hh - 12 * k)
  }

  /** A spark in the corner, so the ability shows without the color too. */
  private drawAbilityBadge(): void {
    this.abilityBadge.visible = this.data.hasAbility
    if (!this.data.hasAbility) return
    const k = this.textScale
    this.abilityBadge.position.set(-this.cardWidth / 2 + 14 * k, -this.cardHeight / 2 + 14 * k)
    this.abilityBadge
      .clear()
      .circle(0, 0, 13 * k)
      .fill({ color: ABILITY_COLOR })
      .stroke({ width: 2, color: COLORS.ink })
      .star(0, 0, 4, 9 * k, 3.5 * k)
      .fill({ color: COLORS.white })
      .stroke({ width: 1.5, color: COLORS.ink })
  }

  private drawDieBadge(): void {
    const { attackDieBonus: val, blocking } = this.data
    const show = blocking || val !== null
    this.dieBadgeBg.visible = show
    this.dieBadgeText.visible = show && !blocking
    if (!show) return
    const k = this.textScale
    const x = this.cardWidth / 2 - 14 * k
    const y = -this.cardHeight / 2 + 14 * k
    this.dieBadgeBg
      .clear()
      .circle(x, y, 13 * k)
      .fill({ color: blocking ? COLORS.mana : COLORS.gold })
      .stroke({ width: 2, color: COLORS.ink })
    if (blocking) {
      const s = 7 * k
      this.dieBadgeBg
        .moveTo(x, y - s)
        .lineTo(x + s * 0.85, y - s * 0.6)
        .quadraticCurveTo(x + s * 0.85, y + s * 0.6, x, y + s * 1.1)
        .quadraticCurveTo(x - s * 0.85, y + s * 0.6, x - s * 0.85, y - s * 0.6)
        .closePath()
        .fill({ color: COLORS.white })
        .stroke({ width: 2, color: COLORS.ink })
      return
    }
    this.dieBadgeText.text = `+${val}`
    this.dieBadgeText.position.set(x, y)
  }
}
