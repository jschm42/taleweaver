import type { CombatSoundPlayer } from '@/components/game/combat/combatSounds'
import { COLORS } from '@/components/game/combat/arena/palette'
import { easeInQuad, easeOutBack } from '@/components/game/combat/arena/tween'
import type { CardRarity, DuelLogEntry, DuelSide } from '@/types/cards'
import { attackDieBonus } from '@/utils/duelDice'
import { remarkSpeaker, type DuelSpeaker } from '@/utils/duelSpeech'
import type { TalewyrdBoardRenderer } from './TalewyrdBoardRenderer'
import { formatShortKeyword } from './types'

const GHOST_HOLD_MS = 350
const NUM_PATHS = 3

/** A fighter card that speaks; without one the opponent does. */
export interface FighterSpeaker extends DuelSpeaker {
  side: DuelSide
  path: number
}

export type BanterSpeakHandler = (line: string, fighter?: FighterSpeaker) => Promise<void>
export type CardVisualMeta = { imageUrl: string | null; rarity: CardRarity }
export type CardMetaResolver = (cardId: string) => CardVisualMeta

/** Turns Talewyrd DuelLogEntry records into PixiJS animations and sound effects. */
export class TalewyrdEventPlayer {
  private readonly handlers: Record<string, (entry: DuelLogEntry) => Promise<void>>

  constructor(
    private readonly renderer: TalewyrdBoardRenderer,
    private readonly speak: BanterSpeakHandler,
    private readonly sounds: CombatSoundPlayer,
    private readonly resolveCardMeta: CardMetaResolver = () => ({ imageUrl: null, rarity: 'COMMON' }),
    private readonly playBanterSfx: () => boolean = () => true,
    /** Shows a card the opponent played until it has been read. */
    private readonly revealTrick: (cardId: string) => Promise<void> = async () => {},
    /** Tumbles these dice of a side in its tray. */
    private readonly rollDice: (side: DuelSide, indices: number[]) => Promise<void> = async () => {},
  ) {
    this.handlers = {
      start: (e) => this.onStart(e),
      turn_start: (e) => this.onTurnStart(e),
      roll_off: (e) => this.onRollOff(e),
      roll: (e) => this.onRoll(e),
      reroll: (e) => this.onReroll(e),
      play: (e) => this.onPlay(e),
      assign: (e) => this.onAssign(e),
      ability: (e) => this.onAbility(e),
      sacrifice: (e) => this.onSacrifice(e),
      block: (e) => this.onStance(e, true),
      stop_block: (e) => this.onStance(e, false),
      spark: (e) => this.onSpark(e),
      intercept: (e) => this.onIntercept(e),
      attack: (e) => this.onAttack(e),
      damage: (e) => this.onDamage(e),
      heal: (e) => this.onHeal(e),
      buff: (e) => this.onBuff(e),
      ember: (e) => this.onEmber(e),
      draw: (e) => this.onDraw(e),
      bounce: (e) => this.onBounce(e),
      fall: (e) => this.onFall(e),
      destroy: (e) => this.onDestroy(e),
      seal_break: (e) => this.onSealBreak(e),
      echo: (e) => this.onEcho(e),
      fatigue: (e) => this.onFatigue(e),
      banter: (e) => this.onBanter(e),
      fighter_remark: (e) => this.onFighterRemark(e),
      finish: (e) => this.onFinish(e),
      concede: (e) => this.onFinish(e),
    }
  }

  async play(entry: DuelLogEntry): Promise<void> {
    this.countEmber(entry)
    const handler = this.handlers[entry.kind]
    if (handler) await handler(entry)
  }

  /** Shows the Ember left after an event, and what it cost. */
  private countEmber({ kind, meta }: DuelLogEntry): void {
    if (typeof meta.ember !== 'number') return
    const side = this.side(meta.side)
    this.renderer.heroCrest(side)?.setEmber(meta.ember)
    const cost = kind === 'reroll' ? 1 : Number(meta.cost) || 0
    if (cost > 0) void this.floatEmber(side, -cost)
  }

  private floatEmber(side: DuelSide, change: number): Promise<void> {
    const { x, y } = this.renderer.heroCenter(side)
    const text = `${change > 0 ? '+' : '\u2212'}${Math.abs(change)} Ember`
    return this.renderer.effects.floatText({ x: x + 80, y }, text, COLORS.gold, 20)
  }

  private side(raw: unknown): DuelSide {
    return raw === 'opponent' ? 'opponent' : 'player'
  }

  private async onStart(e: DuelLogEntry): Promise<void> {
    this.sounds.play('fight_start')
    const text = this.side(e.meta.first_side) === 'player' ? 'YOU GO FIRST!' : 'OPPONENT GOES FIRST!'
    await this.renderer.effects.banner(this.renderer.center(), text, COLORS.gold, 700, 44, this.renderer.width)
  }

  /** Both sides throw one die for the first turn, at the same time. */
  private async onRollOff(e: DuelLogEntry): Promise<void> {
    const { effects, width } = this.renderer
    const isTie = e.meta.player === e.meta.opponent
    // At once with the banner: the dice would show their result while they wait for it.
    await Promise.all([
      this.tumble('player', [0], false),
      this.tumble('opponent', [0], false),
      effects.banner(this.renderer.center(), 'ROLL FOR THE FIRST TURN', COLORS.gold, 800, 36, width),
    ])
    if (isTie) await effects.banner(this.renderer.center(), 'TIE! ROLL AGAIN', COLORS.gold, 500, 36, width)
  }

  private async onTurnStart(e: DuelLogEntry): Promise<void> {
    const s = this.side(e.meta.side)
    for (let path = 0; path < NUM_PATHS; path += 1) this.setBlocking(s, path, false)
    this.sounds.play(s === 'player' ? 'player_turn' : 'round_start')
    const text = s === 'player' ? 'YOUR TURN' : 'OPPONENT TURN'
    const color = s === 'player' ? COLORS.player : COLORS.enemy
    await this.renderer.effects.banner(this.renderer.center(), text, color, 260, 36)
  }

  private async onRoll(e: DuelLogEntry): Promise<void> {
    const dice = (e.meta.dice as { is_star: boolean }[] | undefined) ?? []
    if (!dice.length) return
    await this.tumble(this.side(e.meta.side), dice.map((_, index) => index), dice.some((die) => die.is_star))
  }

  private async onReroll(e: DuelLogEntry): Promise<void> {
    await this.tumble(this.side(e.meta.side), [Number(e.meta.die_index)], Boolean(e.meta.is_star))
  }

  /** The dice roll where they lie, beside the portrait of their side. */
  private async tumble(side: DuelSide, indices: number[], hasStar: boolean): Promise<void> {
    this.sounds.play('dice_roll')
    await this.rollDice(side, indices)
    if (!hasStar) return
    this.sounds.play('buff')
    await this.renderer.effects.floatText(this.renderer.diceCenter(side), '★ STAR!', COLORS.gold, 20)
  }

  private async onPlay(e: DuelLogEntry): Promise<void> {
    const s = this.side(e.meta.side)
    const kind = String(e.meta.card_kind || '')
    const name = String(e.meta.card_name || 'Card')
    if (Array.isArray(e.meta.die_indices)) await this.payDice(s, e.meta.die_indices.length)
    if (kind === 'FIGHTER' && typeof e.meta.path === 'number') {
      const cardId = String(e.meta.card_id || '')
      const meta = cardId ? this.resolveCardMeta(cardId) : { imageUrl: null, rarity: 'COMMON' as CardRarity }
      this.sounds.play('engage')
      await this.renderer.spawnFighter({
        uid: String(e.meta.uid || `${s}-${e.meta.path}`),
        cardId,
        name,
        imageUrl: meta.imageUrl,
        rarity: meta.rarity,
        path: e.meta.path,
        side: s,
        might: Number(e.meta.might || 0),
        mightBonus: 0,
        endurance: Number(e.meta.endurance || 1),
        maxEndurance: Number(e.meta.endurance || 1),
        keywords: Array.isArray(e.meta.keywords) ? e.meta.keywords.map(String) : [],
        attackDieBonus: null,
        canAttack: false,
        blocking: false,
        isDieTarget: false,
        hasAbility: false,
      })
      void this.renderer.effects.burst(
        this.renderer.slotCenter(s, e.meta.path),
        s === 'player' ? COLORS.player : COLORS.enemy,
        12,
        60,
      )
      return
    }
    if (kind === 'SEAL') {
      const { x, y, w, h } = this.renderer.sealColumn(s)
      const pt = { x, y }
      this.sounds.play('buff')
      await Promise.all([
        this.renderer.effects.aura(pt, w, h, COLORS.attribute),
        this.renderer.effects.floatText(pt, name, COLORS.attribute, 24),
      ])
      return
    }
    const pt = this.renderer.heroCenter(s)
    this.sounds.play('cast_magic')
    if (s === 'opponent') await this.revealTrick(String(e.meta.card_id || ''))
    await Promise.all([
      this.renderer.effects.burst(pt, COLORS.gold, 16, 70),
      this.renderer.effects.floatText(pt, name, COLORS.gold, 24),
    ])
  }

  private async onAssign(e: DuelLogEntry): Promise<void> {
    const s = this.side(e.meta.side)
    const path = Number(e.meta.path)
    const value = Number(e.meta.value || 1)
    const isStar = Boolean(e.meta.is_star)
    const card = this.renderer.fighterCard(s, path)
    this.sounds.play('ability')
    const to = this.renderer.slotCenter(s, path)
    await this.renderer.diceOverlay.flyDieToken(this.renderer.diceCenter(s), to, value, isStar)
    if (card) {
      card.setData({ ...card.data, attackDieBonus: attackDieBonus(value, card.data.keywords) })
      await this.renderer.tween.to(card.scale, { x: 1.09, y: 1.09 }, 110, easeOutBack)
      void this.renderer.tween.to(card.scale, { x: 1, y: 1 }, 180)
    }
  }

  private async onAbility(e: DuelLogEntry): Promise<void> {
    const s = this.side(e.meta.side)
    const path = Number(e.meta.path)
    const pt = this.renderer.slotCenter(s, path)
    this.sounds.play('ability')
    await Promise.all([
      this.renderer.impact.ring(pt, COLORS.attribute, 70),
      this.renderer.effects.burst(pt, COLORS.attribute, 12, 55),
    ])
  }

  /** The dice a card costs burn up beside the portrait. */
  private async payDice(side: DuelSide, count: number): Promise<void> {
    const pt = this.renderer.diceCenter(side)
    this.sounds.play('cast_magic')
    await Promise.all([
      this.renderer.effects.burst(pt, COLORS.hp, 14, 60),
      this.renderer.effects.floatText(pt, `-${count} ${count === 1 ? 'DIE' : 'DICE'}`, COLORS.hp, 20),
    ])
  }

  private setBlocking(side: DuelSide, path: number, blocking: boolean): void {
    const card = this.renderer.fighterCard(side, path)
    if (card && card.data.blocking !== blocking) card.setData({ ...card.data, blocking })
  }

  private async onStance(e: DuelLogEntry, blocking: boolean): Promise<void> {
    const side = this.side(e.meta.side)
    const path = Number(e.meta.path)
    this.setBlocking(side, path, blocking)
    if (!blocking) return
    const pt = this.renderer.slotCenter(side, path)
    const { w, h } = this.renderer.cardSize()
    this.sounds.play('buff')
    await Promise.all([
      this.renderer.effects.aura(pt, w, h, COLORS.mana),
      this.renderer.effects.floatText(pt, 'BLOCK', COLORS.mana, 24),
    ])
  }

  private async onSacrifice(e: DuelLogEntry): Promise<void> {
    const side = this.side(e.meta.side)
    const pt = this.renderer.slotCenter(side, Number(e.meta.path))
    const { w, h } = this.renderer.cardSize()
    const count = Array.isArray(e.meta.die_indices) ? e.meta.die_indices.length : 1
    this.sounds.play('cast_magic')
    await Promise.all([
      this.renderer.effects.projectile(this.renderer.heroCenter(side), pt, COLORS.hp),
      this.renderer.effects.floatText(pt, `SACRIFICE ${count}`, COLORS.hp, 24),
      this.renderer.effects.aura(pt, w, h, COLORS.hp),
    ])
  }

  private async onSpark(e: DuelLogEntry): Promise<void> {
    const fromSide = this.side(e.meta.source_side)
    const toSide = this.side(e.meta.target_side)
    const from = this.renderer.slotCenter(fromSide, Number(e.meta.source_path || 0))
    const to = e.meta.to_vitality
      ? this.renderer.heroCenter(toSide)
      : this.renderer.slotCenter(toSide, Number(e.meta.target_path || 0))
    this.sounds.play('cast_magic')
    await this.renderer.effects.projectile(from, to, COLORS.gold)
    if (e.meta.to_vitality) {
      await this.applyVitalityDelta(toSide, -Number(e.meta.amount || 0), 'SPARK')
    }
  }

  private async onIntercept(e: DuelLogEntry): Promise<void> {
    const s = this.side(e.meta.warden_side)
    const path = Number(e.meta.warden_path)
    const card = this.renderer.fighterCard(s, path)
    this.sounds.play('buff')
    if (card) void this.renderer.tween.to(card.flashColor(COLORS.gold), { alpha: 0 }, 320)
    await this.renderer.effects.floatText(this.renderer.slotCenter(s, path), 'WARDEN!', COLORS.gold, 24)
  }

  private async onAttack(e: DuelLogEntry): Promise<void> {
    const aSide = this.side(e.meta.attacker_side)
    const tSide = this.side(e.meta.target_side)
    const aPath = Number(e.meta.attacker_path)
    const attacker = this.renderer.fighterCard(aSide, aPath)
    const to = e.meta.to_vitality
      ? this.renderer.heroCenter(tSide)
      : this.renderer.slotCenter(tSide, Number(e.meta.target_path ?? aPath))
    this.sounds.play('swing_melee')
    if (attacker) {
      const restZ = 20 + aPath
      attacker.zIndex = 200
      const lx = attacker.home.x + (to.x - attacker.home.x) * 0.55
      const ly = attacker.home.y + (to.y - attacker.home.y) * 0.55
      await this.renderer.tween.to(attacker, { x: lx, y: ly }, 150, easeInQuad)
      const returnBack = this.renderer.tween.to(attacker, { x: attacker.home.x, y: attacker.home.y }, 240, easeOutBack)
      if (e.meta.to_vitality) {
        if (e.meta.soaring) {
          void this.renderer.effects.floatText(this.renderer.slotCenter(tSide, aPath), 'SOARING!', COLORS.gold, 24)
        }
        await Promise.all([returnBack, this.applyVitalityDelta(tSide, -Number(e.meta.amount || 0))])
      } else {
        await returnBack
      }
      attacker.position.set(attacker.home.x, attacker.home.y)
      attacker.zIndex = restZ
      return
    }
    if (e.meta.to_vitality) {
      if (e.meta.soaring) {
        void this.renderer.effects.floatText(this.renderer.slotCenter(tSide, aPath), 'SOARING!', COLORS.gold, 24)
      }
      await this.applyVitalityDelta(tSide, -Number(e.meta.amount || 0))
    }
  }

  private async onDamage(e: DuelLogEntry): Promise<void> {
    const tSide = this.side(e.meta.target_side)
    const amount = Number(e.meta.amount || 0)
    if (e.meta.to_vitality) {
      const label = e.meta.breakthrough ? `BREAKTHROUGH -${amount}` : undefined
      await this.applyVitalityDelta(tSide, -amount, label)
      return
    }
    const path = Number(e.meta.target_path)
    const card = this.renderer.fighterCard(tSide, path)
    const pt = this.renderer.slotCenter(tSide, path)
    const heavy = amount >= 6
    this.sounds.play(heavy ? 'hit_crit' : 'hit_melee')
    this.renderer.hitStop(heavy ? 110 : 60)

    const jobs: Promise<void>[] = [
      this.renderer.impact.slash(pt, heavy ? COLORS.gold : COLORS.white, heavy),
      this.renderer.effects.burst(pt, COLORS.hp, heavy ? 22 : 12, heavy ? 85 : 55),
      this.renderer.effects.floatText(pt, e.meta.thorns ? `THORNS -${amount}` : `-${amount}`, COLORS.hp, heavy ? 34 : 28),
    ]
    const parried = Number(e.meta.blocked || 0)
    if (parried > 0) {
      this.setBlocking(tSide, path, false)
      jobs.push(this.renderer.effects.floatText({ x: pt.x, y: pt.y - 50 }, `BLOCK -${parried}`, COLORS.mana, 20))
    }
    const held = [
      Number(e.meta.tough_blocked || 0) > 0 ? `TOUGH -${e.meta.tough_blocked}` : '',
      Number(e.meta.wall_blocked || 0) > 0 ? `WALL -${e.meta.wall_blocked}` : '',
    ].filter(Boolean)
    if (held.length > 0) {
      jobs.push(this.renderer.effects.floatText({ x: pt.x, y: pt.y - 26 }, held.join('  '), COLORS.mana, 18))
    }
    if (card) {
      jobs.push(
        this.renderer.tween.to(card.flashColor(heavy ? COLORS.white : COLORS.hp), { alpha: 0 }, 340),
        this.renderer.effects.shake(card, heavy ? 10 : 6, 260),
      )
      const from = card.displayedEndurance
      const target = Math.max(0, Number(e.meta.endurance_after ?? from - amount))
      jobs.push(this.drainFighterBar(card, from, target))
    }
    if (heavy) jobs.push(this.renderer.quake(8), this.renderer.flash(COLORS.white, 0.2))
    await Promise.all(jobs)
  }

  private async drainFighterBar(card: NonNullable<ReturnType<TalewyrdBoardRenderer['fighterCard']>>, from: number, to: number): Promise<void> {
    await this.renderer.tween.run(180, (p) => card.setDisplayedEndurance(from + (to - from) * p))
    if (to >= from) return
    const ghostFrom = card.ghostEndurance
    await this.renderer.tween.wait(GHOST_HOLD_MS)
    await this.renderer.tween.run(380, (p) => card.setGhostEndurance(ghostFrom + (to - ghostFrom) * p))
  }

  private async applyVitalityDelta(side: DuelSide, delta: number, caption?: string): Promise<void> {
    const crest = this.renderer.heroCrest(side)
    const pt = this.renderer.heroCenter(side)
    const heavy = Math.abs(delta) >= 5
    const isHit = delta < 0
    this.sounds.play(isHit ? (heavy ? 'hit_crit' : 'hit_magic') : 'heal')
    const jobs: Promise<void>[] = [
      this.renderer.effects.floatText(pt, caption || `${delta > 0 ? '+' : ''}${delta} VIT`, isHit ? COLORS.hp : COLORS.hpGain, heavy ? 34 : 26),
      isHit ? this.renderer.impact.ring(pt, COLORS.hp, heavy ? 90 : 64) : this.renderer.effects.burst(pt, COLORS.hpGain, 12, 60),
    ]
    if (crest) {
      jobs.push(this.renderer.tween.to(crest.flashColor(isHit ? COLORS.hp : COLORS.hpGain), { alpha: 0 }, 360))
      const from = crest.displayedVitality
      const target = Math.max(0, Math.min(crest.data.maxVitality, from + delta))
      jobs.push(this.drainVitalityBar(crest, from, target))
    }
    const cornerPortrait = this.renderer.portrait(side)
    if (cornerPortrait) {
      jobs.push(
        this.renderer.tween.to(cornerPortrait.flashColor(isHit ? COLORS.hp : COLORS.hpGain), { alpha: 0 }, 380),
      )
    }
    if (isHit && heavy) jobs.push(this.renderer.quake(9), this.renderer.flash(COLORS.hp, 0.25))
    await Promise.all(jobs)
  }

  private async drainVitalityBar(crest: NonNullable<ReturnType<TalewyrdBoardRenderer['heroCrest']>>, from: number, to: number): Promise<void> {
    await this.renderer.tween.run(220, (p) => crest.setDisplayedVitality(from + (to - from) * p))
    if (to >= from) return
    const ghostFrom = crest.ghostVitality
    await this.renderer.tween.wait(GHOST_HOLD_MS)
    await this.renderer.tween.run(400, (p) => crest.setGhostVitality(ghostFrom + (to - ghostFrom) * p))
  }

  private async onHeal(e: DuelLogEntry): Promise<void> {
    const s = this.side(e.meta.target_side)
    const amt = Number(e.meta.amount || 0)
    if (e.meta.to_vitality) {
      await this.applyVitalityDelta(s, amt)
      return
    }
    const path = Number(e.meta.target_path)
    const card = this.renderer.fighterCard(s, path)
    const pt = this.renderer.slotCenter(s, path)
    this.sounds.play('heal')
    const jobs: Promise<void>[] = [
      this.renderer.effects.floatText(pt, `+${amt}`, COLORS.hpGain, 24),
      this.renderer.effects.aura(pt, this.renderer.cardSize().w, this.renderer.cardSize().h, COLORS.hpGain),
    ]
    if (card) {
      const from = card.displayedEndurance
      const to = Math.min(card.data.maxEndurance, Number(e.meta.endurance_after ?? from + amt))
      jobs.push(this.renderer.tween.run(300, (p) => card.setDisplayedEndurance(from + (to - from) * p)))
    }
    await Promise.all(jobs)
  }

  private async onBuff(e: DuelLogEntry): Promise<void> {
    const s = this.side(e.meta.target_side)
    const path = Number(e.meta.target_path)
    const card = this.renderer.fighterCard(s, path)
    const pt = this.renderer.slotCenter(s, path)
    this.sounds.play('buff')
    const label = e.meta.stat === 'keyword' ? `+ ${formatShortKeyword(String(e.meta.keyword))}` : `+${e.meta.amount} Might`
    if (card && Array.isArray(e.meta.keywords)) {
      card.setData({ ...card.data, keywords: e.meta.keywords.map(String) })
    }
    if (card && e.meta.stat === 'might') {
      card.setData({ ...card.data, mightBonus: card.data.mightBonus + Number(e.meta.amount || 0) })
    }
    await Promise.all([
      this.renderer.effects.aura(pt, this.renderer.cardSize().w, this.renderer.cardSize().h, COLORS.attribute),
      this.renderer.effects.floatText(pt, label, COLORS.attribute, 22),
    ])
  }

  private async onEmber(e: DuelLogEntry): Promise<void> {
    await this.floatEmber(this.side(e.meta.side), Number(e.meta.amount) || 1)
  }

  private async onDraw(e: DuelLogEntry): Promise<void> {
    const s = this.side(e.meta.side)
    const pt = this.renderer.heroCenter(s)
    const n = Number(e.meta.count || 1)
    await this.renderer.effects.floatText({ x: pt.x - 80, y: pt.y }, `+${n} Card${n === 1 ? '' : 's'}`, COLORS.mana, 20)
  }

  private async onBounce(e: DuelLogEntry): Promise<void> {
    const s = this.side(e.meta.target_side)
    const path = Number(e.meta.target_path)
    const card = this.renderer.fighterCard(s, path)
    const pt = this.renderer.slotCenter(s, path)
    this.sounds.play('ability')
    if (card) {
      await Promise.all([
        this.renderer.effects.floatText(pt, 'RETURNED', COLORS.mana, 22),
        this.renderer.tween.to(card, { y: s === 'player' ? this.renderer.height + 60 : -60, alpha: 0 }, 320),
      ])
      this.renderer.removeFighter(s, path)
    }
  }

  private async onDestroy(e: DuelLogEntry): Promise<void> {
    const pt = this.renderer.slotCenter(this.side(e.meta.target_side), Number(e.meta.target_path))
    this.sounds.play('cast_magic')
    await Promise.all([
      this.renderer.impact.ring(pt, COLORS.hp, 110),
      this.renderer.effects.floatText(pt, 'DESTROYED', COLORS.hp, 26),
    ])
  }

  private async onSealBreak(e: DuelLogEntry): Promise<void> {
    const { x, y, w, h } = this.renderer.sealColumn(this.side(e.meta.side))
    const pt = { x, y }
    this.sounds.play('enemy_defeated')
    await Promise.all([
      this.renderer.impact.shards(pt, w, h / 3, COLORS.gold),
      this.renderer.effects.floatText(pt, 'SEAL BROKEN', COLORS.hp, 22),
    ])
  }

  private async onFall(e: DuelLogEntry): Promise<void> {
    const s = this.side(e.meta.side)
    const path = Number(e.meta.path)
    const card = this.renderer.fighterCard(s, path)
    if (!card) return
    this.sounds.play('enemy_defeated')
    const pt = this.renderer.slotCenter(s, path)
    this.renderer.hitStop(80)
    await this.renderer.effects.shake(card, 8, 220)
    card.gone = true
    await Promise.all([
      this.renderer.impact.shards(pt, card.cardWidth, card.cardHeight, s === 'player' ? COLORS.player : COLORS.enemy),
      this.renderer.tween.to(card, { alpha: 0, rotation: 0.2 }, 380),
    ])
    this.renderer.removeFighter(s, path)
  }

  private async onEcho(e: DuelLogEntry): Promise<void> {
    const s = this.side(e.meta.side)
    const pt = this.renderer.slotCenter(s, Number(e.meta.path))
    this.sounds.play('ability')
    await Promise.all([
      this.renderer.impact.ring(pt, COLORS.mana, 64),
      this.renderer.effects.floatText(pt, 'ECHO!', COLORS.mana, 26),
    ])
  }

  private async onFatigue(e: DuelLogEntry): Promise<void> {
    const s = this.side(e.meta.target_side)
    await this.applyVitalityDelta(s, -Number(e.meta.amount || 2), 'EMPTY DECK -2')
  }

  private async onBanter(e: DuelLogEntry): Promise<void> {
    if (this.playBanterSfx()) this.sounds.play('taunt')
    await this.speak(e.text)
  }

  private async onFighterRemark(e: DuelLogEntry): Promise<void> {
    await this.speak(e.text, {
      ...remarkSpeaker(e),
      side: this.side(e.meta.side),
      path: Number(e.meta.path),
    })
  }

  private async onFinish(e: DuelLogEntry): Promise<void> {
    const won = e.meta.winner === 'player'
    this.sounds.play(won ? 'victory' : 'defeat')
    if (won) {
      await Promise.all([
        this.renderer.effects.banner(this.renderer.center(), 'VICTORY', COLORS.gold, 850, 62, this.renderer.width),
        this.renderer.impact.celebrate(this.renderer.width, this.renderer.height, COLORS.gold),
      ])
      return
    }
    void this.renderer.flash(COLORS.hp, 0.38)
    void this.renderer.quake(10)
    await this.renderer.effects.banner(this.renderer.center(), 'DEFEAT', COLORS.hp, 850, 62, this.renderer.width)
  }
}
