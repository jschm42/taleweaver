import { Container, Graphics, Text } from 'pixi.js'
import type { Point } from '@/components/game/combat/arena/effects'
import { ARENA_FONT, COLORS } from '@/components/game/combat/arena/palette'
import { easeOutCubic, type Tweener } from '@/components/game/combat/arena/tween'

/** Animates the die that flies to a fighter. Rolls tumble in the dice tray (DuelDiceTray.vue). */
export class TalewyrdDiceOverlay extends Container {
  constructor(private readonly tween: Tweener) {
    super()
    this.eventMode = 'none'
    this.interactiveChildren = false
  }

  async flyDieToken(from: Point, to: Point, value: number, isStar: boolean): Promise<void> {
    const token = this.createDieToken(
      isStar ? `★${value}` : String(value),
      6,
      isStar ? COLORS.gold : COLORS.mana,
    )
    token.position.set(from.x, from.y)
    token.scale.set(0.8)
    this.addChild(token)
    const arc = -50
    await this.tween.run(
      340,
      (p) => {
        token.position.set(
          from.x + (to.x - from.x) * p,
          from.y + (to.y - from.y) * p + Math.sin(p * Math.PI) * arc,
        )
        token.rotation = p * Math.PI * 2
      },
      easeOutCubic,
    )
    await this.tween.to(token.scale, { x: 0.2, y: 0.2 }, 120)
    token.destroy({ children: true })
  }

  private createDieToken(faceText: string, sides: number, color: number): Container {
    const container = new Container()
    const body = new Graphics()
      .roundRect(-22, -22, 44, 44, 10)
      .fill({ color: COLORS.panel })
      .stroke({ width: 2.5, color })
    const label = new Text({
      text: faceText,
      style: { fontFamily: ARENA_FONT, fontSize: 18, fill: color, padding: 3 },
    })
    label.anchor.set(0.5, 0.58)
    const sideLabel = new Text({
      text: `d${sides}`,
      style: { fontFamily: ARENA_FONT, fontSize: 9, fill: COLORS.passive, padding: 3 },
    })
    sideLabel.anchor.set(0.5, 0.5)
    sideLabel.position.set(0, 14)
    container.addChild(body, label, sideLabel)
    return container
  }
}
