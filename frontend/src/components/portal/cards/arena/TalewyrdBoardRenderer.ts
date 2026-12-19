import {
  Application,
  Assets,
  Container,
  FillGradient,
  Graphics,
  Text,
  type FederatedPointerEvent,
} from 'pixi.js'
import { ArenaEffects, type Point } from '@/components/game/combat/arena/effects'
import { ImpactEffects } from '@/components/game/combat/arena/impactFx'
import { ARENA_FONT, COLORS } from '@/components/game/combat/arena/palette'
import { easeOutBack, Tweener } from '@/components/game/combat/arena/tween'
import type { DuelSide } from '@/types/cards'
import { TalewyrdCornerPortrait } from './TalewyrdCornerPortrait'
import { TalewyrdDiceOverlay } from './TalewyrdDiceOverlay'
import { TalewyrdFighterCard } from './TalewyrdFighterCard'
import { TalewyrdHeroCrest } from './TalewyrdHeroCrest'
import type { TalewyrdBoardSnapshot, TalewyrdFighterData } from './types'

const PATH_NAMES = ['LEFT', 'MIDDLE', 'RIGHT']
const NUM_PATHS = 3
const CARD_RATIO = 0.67

function slotKey(side: DuelSide, path: number): string {
  return `${side}:${path}`
}

/** Owns the PixiJS v8 tabletop canvas for Talewyrd: crests, 3x2 path slots, fighter cards, FX. */
export class TalewyrdBoardRenderer {
  readonly app = new Application()
  readonly stage = new Container()
  tween!: Tweener
  effects!: ArenaEffects
  impact!: ImpactEffects
  diceOverlay!: TalewyrdDiceOverlay
  calm = false

  onPathClick: ((side: DuelSide, path: number) => void) | null = null
  onHover: ((fighter: TalewyrdFighterData | null, event: MouseEvent | null) => void) | null = null
  onInspect: ((fighter: TalewyrdFighterData) => void) | null = null

  private readonly preventContextMenu = (e: MouseEvent): void => {
    e.preventDefault()
  }
  private readonly backdrop = new Graphics()
  private readonly portraitLayer = new Container()
  private readonly slotLayer = new Container()
  private readonly heroLayer = new Container()
  private readonly cardLayer = new Container({ sortableChildren: true })
  private readonly fxLayer = new Container()
  private readonly cards = new Map<string, TalewyrdFighterCard>()
  private readonly pedestals = new Map<string, Graphics>()
  private readonly laneLabels: Text[] = []
  private laneGradient: FillGradient | null = null
  private playerPortrait: TalewyrdCornerPortrait | null = null
  private opponentPortrait: TalewyrdCornerPortrait | null = null
  private playerCrest: TalewyrdHeroCrest | null = null
  private opponentCrest: TalewyrdHeroCrest | null = null
  private snapshot: TalewyrdBoardSnapshot | null = null
  private resizeObserver: ResizeObserver | null = null
  private initPromise: Promise<boolean> | null = null
  private phase = 0
  private ready = false
  private destroyed = false

  init(host: HTMLElement): Promise<boolean> {
    this.initPromise = this.doInit(host)
    return this.initPromise
  }

  private async doInit(host: HTMLElement): Promise<boolean> {
    // TaleWeaver's CSP forbids blob: workers, so load images via main-thread <img>.
    Assets.setPreferences({
      preferWorkers: false,
      preferCreateImageBitmap: false,
      crossOrigin: 'anonymous',
    })
    try {
      await document.fonts?.load('18px Acme')
    } catch {
      // Fallback font is fine.
    }
    await this.app.init({
      resizeTo: host,
      backgroundAlpha: 0,
      antialias: true,
      autoDensity: true,
      resolution: Math.min(2, window.devicePixelRatio || 1),
      eventFeatures: {
        move: true,
        globalMove: false,
        click: true,
        wheel: false,
      },
    })
    if (this.destroyed) {
      this.app.destroy({ removeView: true, releaseGlobalResources: true }, { children: true })
      return false
    }
    host.appendChild(this.app.canvas)
    this.app.canvas.addEventListener('contextmenu', this.preventContextMenu)
    this.resizeObserver = new ResizeObserver(() => this.app.queueResize())
    this.resizeObserver.observe(host)

    // Decorative layers skip hit testing so clicks always reach cards & pedestals.
    this.backdrop.eventMode = 'none'
    this.portraitLayer.eventMode = 'none'
    this.portraitLayer.interactiveChildren = false
    this.heroLayer.eventMode = 'none'
    this.heroLayer.interactiveChildren = false
    this.fxLayer.eventMode = 'none'
    this.fxLayer.interactiveChildren = false

    this.tween = new Tweener(this.app.ticker)
    this.effects = new ArenaEffects(this.fxLayer, this.tween)
    this.impact = new ImpactEffects(this.fxLayer, this.tween)
    this.diceOverlay = new TalewyrdDiceOverlay(this.tween)

    this.stage.addChild(
      this.backdrop,
      this.portraitLayer,
      this.slotLayer,
      this.heroLayer,
      this.cardLayer,
      this.fxLayer,
      this.diceOverlay,
    )
    this.app.stage.addChild(this.stage)
    this.initPedestals()
    this.app.renderer.on('resize', () => this.relayout(false))
    this.app.ticker.add((ticker) => {
      this.phase += ticker.deltaMS / 280
      this.cards.forEach((card) => card.pulse(this.phase))
    })
    this.ready = true
    if (this.snapshot) this.sync(this.snapshot, true)
    return true
  }

  get width(): number {
    return this.ready ? this.app.screen.width : 0
  }

  get height(): number {
    return this.ready ? this.app.screen.height : 0
  }

  center(): Point {
    return { x: this.width * 0.5, y: this.height * 0.52 }
  }

  slotCenter(side: DuelSide, path: number): Point {
    const pw = this.portraitSize().w
    const colGap = Math.min(190, Math.max(106, (this.width - pw * 1.35) * 0.29))
    const x = this.width * 0.5 + (path - 1) * colGap
    const oppY = this.height * 0.34
    const plyY = this.height * 0.67
    return { x, y: side === 'opponent' ? oppY : plyY }
  }

  heroCenter(side: DuelSide): Point {
    const pw = this.portraitSize().w
    const crestW = this.crestSize().w
    if (side === 'opponent') {
      const x = Math.max(
        crestW * 0.5 + 16,
        Math.min(this.width * 0.5 - pw * 0.28, this.width - pw - crestW * 0.5 - 12),
      )
      return { x, y: Math.max(34, this.height * 0.09) }
    }
    const x = Math.min(
      this.width - crestW * 0.5 - 16,
      Math.max(this.width * 0.5 + pw * 0.28, pw + crestW * 0.5 + 12),
    )
    return { x, y: this.height - Math.max(32, this.height * 0.088) }
  }

  portraitSpeechAnchor(side: DuelSide): Point {
    const { w: pw, h: ph } = this.portraitSize()
    if (side === 'opponent') {
      return {
        x: Math.max(150, this.width - pw - 96),
        y: Math.max(76, Math.min(130, ph * 0.45)),
      }
    }
    return { x: Math.min(this.width - 150, pw + 96), y: this.height - Math.max(96, ph * 0.45) }
  }

  portrait(side: DuelSide): TalewyrdCornerPortrait | null {
    return side === 'opponent' ? this.opponentPortrait : this.playerPortrait
  }

  heroTop(side: DuelSide): Point {
    const c = this.heroCenter(side)
    return { x: c.x, y: c.y - this.crestSize().h * 0.5 }
  }

  fighterCard(side: DuelSide, path: number): TalewyrdFighterCard | undefined {
    return this.cards.get(slotKey(side, path))
  }

  heroCrest(side: DuelSide): TalewyrdHeroCrest | null {
    return side === 'opponent' ? this.opponentCrest : this.playerCrest
  }

  sync(snapshot: TalewyrdBoardSnapshot, snapDisplayed: boolean): void {
    this.snapshot = snapshot
    if (!this.ready) return
    const pSz = this.portraitSize()
    if (!this.opponentPortrait) {
      this.opponentPortrait = new TalewyrdCornerPortrait('top-right', pSz.w, pSz.h, COLORS.enemy)
      this.portraitLayer.addChild(this.opponentPortrait)
    }
    this.opponentPortrait.setPortrait(snapshot.opponentHero.portraitUrl)
    if (!this.playerPortrait) {
      this.playerPortrait = new TalewyrdCornerPortrait('bottom-left', pSz.w, pSz.h, COLORS.player)
      this.portraitLayer.addChild(this.playerPortrait)
    }
    this.playerPortrait.setPortrait(snapshot.playerHero.portraitUrl)

    const crestSz = this.crestSize()
    if (!this.opponentCrest) {
      this.opponentCrest = new TalewyrdHeroCrest(snapshot.opponentHero, crestSz.w, crestSz.h)
      this.heroLayer.addChild(this.opponentCrest)
    } else {
      this.opponentCrest.setData(snapshot.opponentHero, snapDisplayed)
    }
    if (!this.playerCrest) {
      this.playerCrest = new TalewyrdHeroCrest(snapshot.playerHero, crestSz.w, crestSz.h)
      this.heroLayer.addChild(this.playerCrest)
    } else {
      this.playerCrest.setData(snapshot.playerHero, snapDisplayed)
    }

    const activeKeys = new Set<string>()
    for (const side of ['opponent', 'player'] as DuelSide[]) {
      const list = side === 'opponent' ? snapshot.opponentPaths : snapshot.playerPaths
      for (let path = 0; path < NUM_PATHS; path += 1) {
        const data = list[path]
        const key = slotKey(side, path)
        if (!data) continue
        activeKeys.add(key)
        const existing = this.cards.get(key)
        if (existing) {
          existing.setData(data, snapDisplayed)
        } else {
          this.cards.set(key, this.createCard(data))
        }
      }
    }
    for (const [key, card] of this.cards) {
      if (!activeKeys.has(key)) {
        card.destroy({ children: true })
        this.cards.delete(key)
      }
    }
    this.relayout(true)
  }

  async spawnFighter(data: TalewyrdFighterData): Promise<void> {
    if (!this.ready) return
    const key = slotKey(data.side, data.path)
    const old = this.cards.get(key)
    if (old) {
      old.destroy({ children: true })
      this.cards.delete(key)
    }
    const card = this.createCard(data)
    this.cards.set(key, card)
    const sz = this.cardSize()
    card.resize(sz.w, sz.h)
    const target = this.slotCenter(data.side, data.path)
    card.home = { x: target.x, y: target.y, scale: 1, alpha: 1 }
    card.position.set(target.x, data.side === 'player' ? this.height + sz.h : -sz.h)
    card.alpha = 0
    card.scale.set(0.8)
    await Promise.all([
      this.tween.to(card, { x: target.x, y: target.y, alpha: 1 }, 320, easeOutBack),
      this.tween.to(card.scale, { x: 1, y: 1 }, 320, easeOutBack),
    ])
  }

  removeFighter(side: DuelSide, path: number): void {
    const key = slotKey(side, path)
    const card = this.cards.get(key)
    if (!card) return
    card.destroy({ children: true })
    this.cards.delete(key)
  }

  async flash(color: number, strength = 0.35): Promise<void> {
    if (this.calm) return
    await this.impact.screenFlash(this.width, this.height, color, strength)
  }

  async quake(strength = 10): Promise<void> {
    if (this.calm) return
    await this.effects.shake(this.stage, strength)
  }

  hitStop(ms: number): void {
    if (!this.calm) this.tween.freeze(ms)
  }

  async playIntro(): Promise<void> {
    if (!this.ready || this.calm) return
    await this.effects.banner(this.center(), 'DUEL!', COLORS.gold, 380, 56, this.width)
  }

  destroy(): void {
    this.destroyed = true
    this.resizeObserver?.disconnect()
    this.resizeObserver = null
    this.laneGradient?.destroy()
    this.laneGradient = null

    if (!this.ready) {
      // Wait for in-flight init() to settle; doInit() destroys cleanly when destroyed === true.
      void this.initPromise
      return
    }
    this.ready = false
    this.app.canvas?.removeEventListener('contextmenu', this.preventContextMenu)
    this.tween.destroy()
    try {
      this.app.ticker?.stop()
    } catch {
      // Ignore if renderer already stopped.
    }
    // Never pass texture:true on stage destroy so Assets-cached textures survive across duels.
    this.app.destroy({ removeView: true, releaseGlobalResources: true }, { children: true })
    this.cards.clear()
  }

  private initPedestals(): void {
    for (const side of ['opponent', 'player'] as DuelSide[]) {
      for (let path = 0; path < NUM_PATHS; path += 1) {
        const g = new Graphics()
        g.eventMode = side === 'player' ? 'static' : 'none'
        g.cursor = side === 'player' ? 'pointer' : 'default'
        if (side === 'player') {
          g.on('pointertap', (e: FederatedPointerEvent) => {
            if (e.button === 0) this.onPathClick?.('player', path)
          })
        }
        this.pedestals.set(slotKey(side, path), g)
        this.slotLayer.addChild(g)
      }
    }
    for (const name of PATH_NAMES) {
      const label = new Text({
        text: name,
        style: {
          fontFamily: ARENA_FONT,
          fontSize: 10,
          fill: COLORS.passive,
          letterSpacing: 2,
          padding: 2,
        },
      })
      label.anchor.set(0.5)
      label.eventMode = 'none'
      this.laneLabels.push(label)
      this.slotLayer.addChild(label)
    }
  }

  private createCard(data: TalewyrdFighterData): TalewyrdFighterCard {
    const sz = this.cardSize()
    const card = new TalewyrdFighterCard(data, sz.w, sz.h)
    card.eventMode = 'static'
    card.cursor = 'pointer'
    card.on('pointertap', (e: FederatedPointerEvent) => {
      if (e.button !== 0) return
      if (card.data.side === 'player') {
        this.onPathClick?.('player', card.data.path)
        return
      }
      this.onInspect?.(card.data)
    })
    card.on('rightclick', () => {
      this.onInspect?.(card.data)
    })
    card.on('pointerover', (e: FederatedPointerEvent) => {
      this.onHover?.(card.data, e.nativeEvent as MouseEvent)
    })
    card.on('pointermove', (e: FederatedPointerEvent) => {
      this.onHover?.(card.data, e.nativeEvent as MouseEvent)
    })
    card.on('pointerout', () => this.onHover?.(null, null))
    this.cardLayer.addChild(card)
    return card
  }

  private cardSize(): { w: number; h: number } {
    const h = Math.max(106, Math.min(168, this.height * 0.255))
    const w = Math.max(78, Math.min(126, Math.round(h * CARD_RATIO)))
    return { w, h: Math.round(h) }
  }

  private portraitSize(): { w: number; h: number } {
    const w = Math.round(Math.max(136, Math.min(250, this.width * 0.24, this.height * 0.48)))
    const h = Math.round(Math.min(this.height * 0.56, w * 1.18))
    return { w, h }
  }

  private crestSize(): { w: number; h: number } {
    const pw = this.portraitSize().w
    return {
      w: Math.max(240, Math.min(440, this.width - pw - 36)),
      h: Math.max(50, Math.min(60, Math.round(this.height * 0.11))),
    }
  }

  private relayout(animate: boolean): void {
    if (!this.ready || !this.snapshot) return
    const { w, h } = this.cardSize()
    const pSz = this.portraitSize()
    const crestSz = this.crestSize()
    this.drawBackdrop(w, h)

    if (this.opponentPortrait) {
      this.opponentPortrait.resize(pSz.w, pSz.h)
      this.opponentPortrait.position.set(this.width - pSz.w, 0)
    }
    if (this.playerPortrait) {
      this.playerPortrait.resize(pSz.w, pSz.h)
      this.playerPortrait.position.set(0, this.height - pSz.h)
    }

    if (this.opponentCrest) {
      this.opponentCrest.resize(crestSz.w, crestSz.h)
      const c = this.heroCenter('opponent')
      this.opponentCrest.position.set(c.x, c.y)
    }
    if (this.playerCrest) {
      this.playerCrest.resize(crestSz.w, crestSz.h)
      const c = this.heroCenter('player')
      this.playerCrest.position.set(c.x, c.y)
    }

    for (let path = 0; path < NUM_PATHS; path += 1) {
      const topSlot = this.slotCenter('opponent', path)
      const botSlot = this.slotCenter('player', path)
      this.laneLabels[path].position.set(topSlot.x, (topSlot.y + botSlot.y) * 0.5)

      for (const side of ['opponent', 'player'] as DuelSide[]) {
        const g = this.pedestals.get(slotKey(side, path))
        const pt = side === 'opponent' ? topSlot : botSlot
        const isEmpty =
          (side === 'player' ? this.snapshot.playerPaths[path] : this.snapshot.opponentPaths[path]) === null
        const highlight = side === 'player' && isEmpty && this.snapshot.summonHighlight
        const strokeColor = highlight ? COLORS.player : side === 'player' ? COLORS.player : COLORS.enemy
        g?.clear()
          .roundRect(-w / 2 - 4, -h / 2 - 4, w + 8, h + 8, 14)
          .fill({ color: highlight ? COLORS.player : COLORS.ink, alpha: highlight ? 0.18 : 0.3 })
          .stroke({ width: highlight ? 2.5 : 1.5, color: strokeColor, alpha: highlight ? 0.95 : 0.38 })
        g?.position.set(pt.x, pt.y)

        const card = this.cards.get(slotKey(side, path))
        if (!card) continue
        card.resize(w, h)
        card.home = { x: pt.x, y: pt.y, scale: 1, alpha: 1 }
        card.zIndex = 20 + path
        if (!animate || card.gone) {
          card.position.set(pt.x, pt.y)
          card.scale.set(1)
          card.alpha = card.gone ? 0 : 1
        } else {
          void this.tween.to(card, { x: pt.x, y: pt.y, alpha: 1 }, 240)
          void this.tween.to(card.scale, { x: 1, y: 1 }, 240)
        }
      }
    }
  }

  private rebuildLaneGradient(): FillGradient {
    this.laneGradient?.destroy()
    this.laneGradient = new FillGradient({
      type: 'linear',
      start: { x: 0, y: 0 },
      end: { x: 0, y: 1 },
      textureSpace: 'global',
      colorStops: [
        { offset: 0, color: COLORS.enemy },
        { offset: 0.5, color: COLORS.gold },
        { offset: 1, color: COLORS.player },
      ],
    })
    return this.laneGradient
  }

  private drawBackdrop(cardW: number, cardH: number): void {
    const w = this.width
    const h = this.height
    const gradient = this.rebuildLaneGradient()
    this.backdrop.clear()
    for (let path = 0; path < NUM_PATHS; path += 1) {
      const opp = this.slotCenter('opponent', path)
      const ply = this.slotCenter('player', path)
      this.backdrop
        .moveTo(opp.x, opp.y + cardH * 0.42)
        .lineTo(ply.x, ply.y - cardH * 0.42)
        .stroke({ width: 2.5, fill: gradient, alpha: 0.35 })
      this.backdrop.ellipse(opp.x, opp.y, cardW * 0.72, cardH * 0.56).fill({ color: COLORS.enemy, alpha: 0.05 })
      this.backdrop.ellipse(ply.x, ply.y, cardW * 0.72, cardH * 0.56).fill({ color: COLORS.player, alpha: 0.05 })
    }
    this.backdrop
      .moveTo(24, h * 0.505)
      .lineTo(w - 24, h * 0.505)
      .stroke({ width: 1, color: COLORS.gold, alpha: 0.2 })
  }
}
