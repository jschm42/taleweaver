import {
  Assets,
  Container,
  Graphics,
  Sprite,
  Text,
  Texture,
  type DestroyOptions,
} from 'pixi.js'
import { ARENA_FONT } from '@/components/game/combat/arena/palette'

export type PortraitCorner = 'bottom-left' | 'top-right'

const MASK_SIZE = 128

function createFeatheredCornerTexture(corner: PortraitCorner): Texture {
  const canvas = document.createElement('canvas')
  canvas.width = MASK_SIZE
  canvas.height = MASK_SIZE
  const ctx = canvas.getContext('2d')
  if (!ctx) return Texture.WHITE

  // Start opaque across the full quad, then fade away along the two inner edges.
  ctx.fillStyle = '#ffffff'
  ctx.fillRect(0, 0, MASK_SIZE, MASK_SIZE)
  ctx.globalCompositeOperation = 'destination-in'

  const hGrad =
    corner === 'bottom-left'
      ? ctx.createLinearGradient(MASK_SIZE * 0.62, 0, MASK_SIZE, 0)
      : ctx.createLinearGradient(MASK_SIZE * 0.38, 0, 0, 0)
  hGrad.addColorStop(0, 'rgba(255,255,255,1)')
  hGrad.addColorStop(0.65, 'rgba(255,255,255,0.48)')
  hGrad.addColorStop(1, 'rgba(255,255,255,0)')
  ctx.fillStyle = hGrad
  ctx.fillRect(0, 0, MASK_SIZE, MASK_SIZE)

  const vGrad =
    corner === 'bottom-left'
      ? ctx.createLinearGradient(0, MASK_SIZE * 0.34, 0, 0)
      : ctx.createLinearGradient(0, MASK_SIZE * 0.66, 0, MASK_SIZE)
  vGrad.addColorStop(0, 'rgba(255,255,255,1)')
  vGrad.addColorStop(0.65, 'rgba(255,255,255,0.48)')
  vGrad.addColorStop(1, 'rgba(255,255,255,0)')
  ctx.fillStyle = vGrad
  ctx.fillRect(0, 0, MASK_SIZE, MASK_SIZE)

  return Texture.from(canvas)
}

/** Generous, frameless character portrait blended into an arena corner via a soft alpha mask. */
export class TalewyrdCornerPortrait extends Container {
  private readonly corner: PortraitCorner
  private readonly photoGroup = new Container()
  private readonly maskSprite: Sprite
  private readonly flash = new Graphics()
  private readonly fallbackGlyph: Text
  private portraitSprite: Sprite | null = null
  private portraitUrl: string | null = null
  private boxWidth: number
  private boxHeight: number

  constructor(corner: PortraitCorner, width: number, height: number, accent: number) {
    super()
    this.corner = corner
    this.boxWidth = width
    this.boxHeight = height
    this.eventMode = 'none'
    this.interactiveChildren = false

    this.fallbackGlyph = new Text({
      text: corner === 'bottom-left' ? '★' : '♛',
      style: { fontFamily: ARENA_FONT, fontSize: 64, fill: accent, padding: 6 },
    })
    this.fallbackGlyph.anchor.set(0.5)
    this.fallbackGlyph.alpha = 0.22

    this.maskSprite = new Sprite(createFeatheredCornerTexture(corner))
    this.flash.alpha = 0

    // PixiJS v8: sprite masks read red channel unless channel: 'alpha' is specified.
    this.photoGroup.addChild(this.fallbackGlyph, this.flash, this.maskSprite)
    this.photoGroup.setMask({ mask: this.maskSprite, channel: 'alpha' })
    this.addChild(this.photoGroup)
    this.layout()
  }

  setPortrait(url: string | null): void {
    if (url === this.portraitUrl) return
    this.portraitUrl = url
    void this.loadPortrait(url)
  }

  resize(width: number, height: number): void {
    if (this.boxWidth === width && this.boxHeight === height) return
    this.boxWidth = width
    this.boxHeight = height
    this.layout()
  }

  flashColor(color: number): Graphics {
    this.flash.clear().rect(0, 0, this.boxWidth, this.boxHeight).fill({ color })
    this.flash.alpha = 0.36
    return this.flash
  }

  override destroy(options?: DestroyOptions): void {
    // Clear mask before destroying mask sprite and its owned canvas texture.
    this.photoGroup.mask = null
    if (this.portraitSprite) {
      this.portraitSprite.destroy()
      this.portraitSprite = null
    }
    this.maskSprite.destroy({ texture: true, textureSource: true })
    super.destroy(options)
  }

  private async loadPortrait(url: string | null): Promise<void> {
    if (this.portraitSprite) {
      this.photoGroup.removeChild(this.portraitSprite)
      this.portraitSprite.destroy()
      this.portraitSprite = null
    }
    if (!url) {
      this.fallbackGlyph.visible = true
      return
    }
    try {
      const texture = await Assets.load<Texture>({ src: url, parser: 'texture' })
      if (this.destroyed || this.portraitUrl !== url || !texture) return
      const sprite = new Sprite(texture)
      this.portraitSprite = sprite
      this.photoGroup.addChildAt(sprite, 0)
      this.fallbackGlyph.visible = false
      this.fitPortrait()
    } catch (err) {
      console.warn('Talewyrd corner portrait load failed', url, err)
      this.fallbackGlyph.visible = true
    }
  }

  private fitPortrait(): void {
    if (!this.portraitSprite) return
    const tex = this.portraitSprite.texture
    const scale = Math.max(
      this.boxWidth / Math.max(1, tex.width),
      this.boxHeight / Math.max(1, tex.height),
    )
    this.portraitSprite.scale.set(scale)
    this.portraitSprite.anchor.set(0.5, 0.36)
    // Same share as the anchor, so the picture always covers the whole box.
    this.portraitSprite.position.set(this.boxWidth * 0.5, this.boxHeight * 0.36)
  }

  private layout(): void {
    this.maskSprite.position.set(0, 0)
    this.maskSprite.width = this.boxWidth
    this.maskSprite.height = this.boxHeight
    const gx = this.corner === 'bottom-left' ? this.boxWidth * 0.36 : this.boxWidth * 0.64
    const gy = this.corner === 'bottom-left' ? this.boxHeight * 0.62 : this.boxHeight * 0.38
    this.fallbackGlyph.position.set(gx, gy)
    this.fitPortrait()
  }
}
