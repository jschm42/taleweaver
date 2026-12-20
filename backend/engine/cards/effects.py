"""Effect building-block execution, deterministic RNG, and damage resolution for Talewyrd."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Optional

from backend.engine.cards.models import (
    BLOCK_REDUCTION,
    EMPTY_DECK_PENALTY,
    HAND_LIMIT,
    MAX_EMBER,
    NUM_PATHS,
    AbilityBlock,
    DuelSide,
    EffectType,
    Keyword,
    TargetType,
    Trigger,
    TurnPhase,
    has_keyword,
    keyword_value,
)
from backend.engine.cards.state import (
    DuelLogEntry,
    FighterInstance,
    MatchState,
    RolledDie,
)


def next_rng(state: MatchState) -> random.Random:
    """Return a deterministic RNG instance derived from ``state.seed`` and ``rng_step``."""
    rng = random.Random(f"{state.seed}:{state.rng_step}")
    state.rng_step += 1
    return rng


def append_log(
    state: MatchState,
    kind: str,
    text: str,
    side: Optional[DuelSide] = None,
    meta: Optional[dict[str, object]] = None,
) -> None:
    """Append a public event entry to the match log."""
    state.log.append(
        DuelLogEntry(
            round_number=state.round_number,
            side=side,
            kind=kind,
            text=text,
            meta=dict(meta or {}),
        )
    )


def allocate_uid(state: MatchState, prefix: str) -> str:
    uid = f"{prefix}_{state.next_uid}"
    state.next_uid += 1
    return uid


def check_victory(state: MatchState) -> bool:
    """Set ``winner`` and ``phase`` when either player's Vitality drops to 0 or below."""
    if state.phase is TurnPhase.FINISHED:
        return True
    p_vit = state.players[DuelSide.PLAYER].vitality
    o_vit = state.players[DuelSide.OPPONENT].vitality
    if o_vit <= 0 and p_vit > 0:
        state.winner = DuelSide.PLAYER
        state.phase = TurnPhase.FINISHED
        append_log(
            state,
            "finish",
            "You win the duel!",
            DuelSide.PLAYER,
            meta={"winner": DuelSide.PLAYER.value},
        )
        return True
    if p_vit <= 0:
        state.winner = DuelSide.OPPONENT
        state.phase = TurnPhase.FINISHED
        append_log(
            state,
            "finish",
            "Your opponent wins the duel!",
            DuelSide.OPPONENT,
            meta={"winner": DuelSide.OPPONENT.value},
        )
        return True
    return False


def has_pair(dice: list[RolledDie]) -> bool:
    """Return True when two rolled dice resolve to the same numeric value."""
    values: set[int] = set()
    for die in dice:
        val = die.resolved_value if die.resolved_value is not None else die.raw_value
        if not isinstance(val, int):
            continue
        if val in values:
            return True
        values.add(val)
    return False


def die_matches_ability(
    ability: AbilityBlock,
    die: Optional[RolledDie],
    all_dice: list[RolledDie],
) -> bool:
    """Check whether an ability's die and pair conditions are satisfied."""
    if ability.pair and not has_pair(all_dice):
        return False
    if ability.die_min is None and ability.die_exact is None:
        return True
    if die is None:
        return False
    val = die.effective_value()
    if ability.die_exact is not None and val != ability.die_exact:
        return False
    return ability.die_min is None or val >= ability.die_min


def draw_cards(state: MatchState, side: DuelSide, count: int) -> None:
    """Draw ``count`` cards for ``side``; missing cards deal fatigue damage."""
    pstate = state.players[side]
    for _ in range(count):
        if not pstate.deck:
            pstate.vitality -= EMPTY_DECK_PENALTY
            append_log(
                state,
                "fatigue",
                f"{side.value.capitalize()} cannot draw and loses {EMPTY_DECK_PENALTY} Vitality.",
                side,
                meta={
                    "target_side": side.value,
                    "to_vitality": True,
                    "amount": EMPTY_DECK_PENALTY,
                    "vitality_after": pstate.vitality,
                },
            )
            check_victory(state)
            if state.phase is TurnPhase.FINISHED:
                return
            continue
        card_id = pstate.deck.pop(0)
        if len(pstate.hand) < HAND_LIMIT:
            pstate.hand.append(card_id)
        else:
            pstate.discard.append(card_id)


def _handle_fighter_fall(state: MatchState, side: DuelSide, fighter: FighterInstance) -> None:
    pstate = state.players[side]
    pstate.paths[fighter.path] = None
    append_log(
        state,
        "fall",
        f"{fighter.name} falls!",
        side,
        meta={
            "side": side.value,
            "path": fighter.path,
            "fighter_uid": fighter.uid,
            "name": fighter.name,
        },
    )
    trigger_abilities(state, side, Trigger.ON_FALL, source_fighter=fighter)
    if (
        has_keyword(fighter.keywords, Keyword.ECHO)
        and not fighter.echo_used
        and len(pstate.hand) < HAND_LIMIT
    ):
        fighter.echo_used = True
        pstate.hand.append(fighter.card_id)
        append_log(
            state,
            "echo",
            f"{fighter.name} returns to hand via Echo.",
            side,
            meta={
                "side": side.value,
                "path": fighter.path,
                "fighter_uid": fighter.uid,
                "name": fighter.name,
            },
        )
        return
    pstate.discard.append(fighter.card_id)


def damage_fighter(
    state: MatchState,
    defender_side: DuelSide,
    path: int,
    raw_amount: int,
    *,
    breakthrough: bool = False,
    is_attack: bool = False,
) -> int:
    """Apply damage to a fighter on ``path``; returns excess damage dealt to Vitality."""
    fighter = state.players[defender_side].paths[path]
    if fighter is None or raw_amount <= 0:
        return 0
    blocked = min(BLOCK_REDUCTION, raw_amount) if is_attack and fighter.blocking else 0
    if blocked:
        fighter.blocking = False
    amount = raw_amount - blocked
    tough = keyword_value(fighter.keywords, Keyword.TOUGH)
    if tough > 0 and fighter.tough_used_round != state.round_number:
        fighter.tough_used_round = state.round_number
        amount = max(0, amount - tough)
    before = fighter.endurance
    tough_blocked = raw_amount - blocked - amount
    fighter.endurance -= amount
    append_log(
        state,
        "damage",
        f"{fighter.name} takes {amount} damage.",
        defender_side,
        meta={
            "target_side": defender_side.value,
            "target_path": path,
            "fighter_uid": fighter.uid,
            "amount": amount,
            "tough_blocked": tough_blocked,
            "blocked": blocked,
            "to_vitality": False,
            "endurance_after": max(0, fighter.endurance),
        },
    )
    excess = max(0, amount - before) if breakthrough else 0
    if fighter.endurance <= 0:
        _handle_fighter_fall(state, defender_side, fighter)
    if excess > 0:
        state.players[defender_side].vitality -= excess
        append_log(
            state,
            "damage",
            f"Breakthrough deals {excess} excess damage to {defender_side.value} Vitality.",
            defender_side,
            meta={
                "target_side": defender_side.value,
                "to_vitality": True,
                "amount": excess,
                "breakthrough": True,
                "vitality_after": state.players[defender_side].vitality,
            },
        )
        check_victory(state)
    return excess


def _fighter_at_or_first(
    state: MatchState, side: DuelSide, *preferred: Optional[int]
) -> Optional[FighterInstance]:
    """The fighter on the first occupied of the ``preferred`` paths, else the leftmost one."""
    paths = state.players[side].paths
    for path in preferred:
        if path is not None and paths[path]:
            return paths[path]
    return next((f for f in paths if f), None)


def _pick_fighter_target(
    state: MatchState,
    caster: DuelSide,
    target: TargetType,
    *,
    source_fighter: Optional[FighterInstance],
    target_path: Optional[int],
) -> tuple[DuelSide, Optional[FighterInstance]]:
    enemy = caster.other()
    result: tuple[DuelSide, Optional[FighterInstance]] = (enemy, None)
    if target is TargetType.SELF:
        result = (caster, source_fighter)
    elif target is TargetType.OPPOSITE_FIGHTER and source_fighter is not None:
        result = (enemy, state.players[enemy].paths[source_fighter.path])
    elif target is TargetType.ALLY_FIGHTER:
        result = (caster, _fighter_at_or_first(state, caster, target_path))
    elif target is TargetType.ENEMY_FIGHTER:
        # Effects nobody aims, such as those of an attack, prefer the fighter opposite.
        opposite = source_fighter.path if source_fighter else None
        result = (enemy, _fighter_at_or_first(state, enemy, target_path, opposite))
    elif target is TargetType.RANDOM_ENEMY_FIGHTER:
        alive = [f for f in state.players[enemy].paths if f]
        result = (enemy, next_rng(state).choice(alive) if alive else None)
    return result


def _all_fighters(state: MatchState, side: DuelSide) -> list[FighterInstance]:
    return [f for f in state.players[side].paths if f is not None]


def _apply_damage(
    state: MatchState,
    caster: DuelSide,
    ability: AbilityBlock,
    amount: int,
    source_fighter: Optional[FighterInstance],
    target_path: Optional[int],
    _die: Optional[RolledDie],
) -> None:
    enemy = caster.other()
    if ability.target is TargetType.ENEMY_VITALITY:
        state.players[enemy].vitality -= amount
        append_log(
            state,
            "damage",
            f"Deals {amount} damage to {enemy.value} Vitality.",
            caster,
            meta={
                "target_side": enemy.value,
                "to_vitality": True,
                "amount": amount,
                "vitality_after": state.players[enemy].vitality,
            },
        )
        check_victory(state)
        return
    if ability.target is TargetType.SELF_VITALITY:
        state.players[caster].vitality -= amount
        append_log(
            state,
            "damage",
            f"Deals {amount} damage to {caster.value} Vitality.",
            caster,
            meta={
                "target_side": caster.value,
                "to_vitality": True,
                "amount": amount,
                "vitality_after": state.players[caster].vitality,
            },
        )
        check_victory(state)
        return
    if ability.target is TargetType.ALL_ENEMY_FIGHTERS:
        for f in list(_all_fighters(state, enemy)):
            damage_fighter(state, enemy, f.path, amount)
        return
    t_side, fighter = _pick_fighter_target(
        state, caster, ability.target, source_fighter=source_fighter, target_path=target_path
    )
    if fighter is not None:
        damage_fighter(state, t_side, fighter.path, amount)


def _apply_heal(
    state: MatchState,
    caster: DuelSide,
    ability: AbilityBlock,
    amount: int,
    source_fighter: Optional[FighterInstance],
    target_path: Optional[int],
    _die: Optional[RolledDie],
) -> None:
    if ability.target is TargetType.SELF_VITALITY:
        pstate = state.players[caster]
        pstate.vitality = min(pstate.max_vitality, pstate.vitality + amount)
        append_log(
            state,
            "heal",
            f"Restores {amount} Vitality.",
            caster,
            meta={
                "target_side": caster.value,
                "to_vitality": True,
                "amount": amount,
                "vitality_after": pstate.vitality,
            },
        )
        return
    if ability.target is TargetType.ALL_ALLY_FIGHTERS:
        for f in _all_fighters(state, caster):
            f.endurance = min(f.max_endurance, f.endurance + amount)
            append_log(
                state,
                "heal",
                f"{f.name} heals {amount}.",
                caster,
                meta={
                    "target_side": caster.value,
                    "target_path": f.path,
                    "fighter_uid": f.uid,
                    "to_vitality": False,
                    "amount": amount,
                    "endurance_after": f.endurance,
                },
            )
        return
    t_side, fighter = _pick_fighter_target(
        state, caster, ability.target, source_fighter=source_fighter, target_path=target_path
    )
    if fighter is not None:
        fighter.endurance = min(fighter.max_endurance, fighter.endurance + amount)
        append_log(
            state,
            "heal",
            f"{fighter.name} heals {amount}.",
            t_side,
            meta={
                "target_side": t_side.value,
                "target_path": fighter.path,
                "fighter_uid": fighter.uid,
                "to_vitality": False,
                "amount": amount,
                "endurance_after": fighter.endurance,
            },
        )


def _apply_draw(
    state: MatchState,
    caster: DuelSide,
    _ability: AbilityBlock,
    amount: int,
    _source: Optional[FighterInstance],
    _tpath: Optional[int],
    _die: Optional[RolledDie],
) -> None:
    if amount > 0:
        append_log(
            state,
            "draw",
            f"Draws {amount} card{'s' if amount != 1 else ''}.",
            caster,
            meta={"side": caster.value, "count": amount},
        )
    draw_cards(state, caster, amount)


def _apply_ember(
    state: MatchState,
    caster: DuelSide,
    _ability: AbilityBlock,
    amount: int,
    _source: Optional[FighterInstance],
    _tpath: Optional[int],
    _die: Optional[RolledDie],
) -> None:
    pstate = state.players[caster]
    pstate.ember = min(MAX_EMBER + 3, pstate.ember + amount)
    append_log(
        state,
        "ember",
        f"Gains {amount} Ember.",
        caster,
        meta={"side": caster.value, "amount": amount},
    )


def _apply_reroll(
    state: MatchState,
    caster: DuelSide,
    _ability: AbilityBlock,
    amount: int,
    _source: Optional[FighterInstance],
    _tpath: Optional[int],
    _die: Optional[RolledDie],
) -> None:
    state.players[caster].extra_rerolls += max(1, amount)


def _apply_die_mod(
    state: MatchState,
    caster: DuelSide,
    _ability: AbilityBlock,
    amount: int,
    _source: Optional[FighterInstance],
    _tpath: Optional[int],
    die: Optional[RolledDie],
) -> None:
    if die is not None:
        die.bonus += amount
        return
    for candidate in state.players[caster].rolled_dice:
        if candidate.assigned_to is None:
            candidate.bonus += amount
            return


def _apply_might_mod(
    state: MatchState,
    caster: DuelSide,
    ability: AbilityBlock,
    amount: int,
    source_fighter: Optional[FighterInstance],
    target_path: Optional[int],
    _die: Optional[RolledDie],
) -> None:
    if ability.target is TargetType.ALL_ALLY_FIGHTERS:
        for f in _all_fighters(state, caster):
            f.might_bonus += amount
            append_log(
                state,
                "buff",
                f"{f.name} gains {'+' if amount >= 0 else ''}{amount} Might.",
                caster,
                meta={
                    "target_side": caster.value,
                    "target_path": f.path,
                    "fighter_uid": f.uid,
                    "stat": "might",
                    "amount": amount,
                },
            )
        return
    _, fighter = _pick_fighter_target(
        state, caster, ability.target, source_fighter=source_fighter, target_path=target_path
    )
    if fighter is not None:
        fighter.might_bonus += amount
        append_log(
            state,
            "buff",
            f"{fighter.name} gains {'+' if amount >= 0 else ''}{amount} Might.",
            caster,
            meta={
                "target_side": caster.value,
                "target_path": fighter.path,
                "fighter_uid": fighter.uid,
                "stat": "might",
                "amount": amount,
            },
        )


def _apply_grant_keyword(
    state: MatchState,
    caster: DuelSide,
    ability: AbilityBlock,
    _amount: int,
    source_fighter: Optional[FighterInstance],
    target_path: Optional[int],
    _die: Optional[RolledDie],
) -> None:
    if not ability.keyword:
        return
    _, fighter = _pick_fighter_target(
        state, caster, ability.target, source_fighter=source_fighter, target_path=target_path
    )
    if fighter is not None and ability.keyword not in fighter.keywords:
        fighter.keywords.append(ability.keyword)
        append_log(
            state,
            "buff",
            f"{fighter.name} gains {ability.keyword}.",
            caster,
            meta={
                "target_side": caster.value,
                "target_path": fighter.path,
                "fighter_uid": fighter.uid,
                "stat": "keyword",
                "keyword": ability.keyword,
            },
        )


def _apply_return_to_hand(
    state: MatchState,
    caster: DuelSide,
    ability: AbilityBlock,
    _amount: int,
    source_fighter: Optional[FighterInstance],
    target_path: Optional[int],
    _die: Optional[RolledDie],
) -> None:
    t_side, fighter = _pick_fighter_target(
        state, caster, ability.target, source_fighter=source_fighter, target_path=target_path
    )
    if fighter is None:
        return
    state.players[t_side].paths[fighter.path] = None
    owner = state.players[t_side]
    if len(owner.hand) < HAND_LIMIT:
        owner.hand.append(fighter.card_id)
    else:
        owner.discard.append(fighter.card_id)
    append_log(
        state,
        "bounce",
        f"{fighter.name} returns to hand.",
        t_side,
        meta={
            "target_side": t_side.value,
            "target_path": fighter.path,
            "fighter_uid": fighter.uid,
            "name": fighter.name,
        },
    )


EffectHandler = Callable[
    [
        MatchState,
        DuelSide,
        AbilityBlock,
        int,
        Optional[FighterInstance],
        Optional[int],
        Optional[RolledDie],
    ],
    None,
]

EFFECT_HANDLERS: dict[EffectType, EffectHandler] = {
    EffectType.DAMAGE: _apply_damage,
    EffectType.HEAL: _apply_heal,
    EffectType.DRAW: _apply_draw,
    EffectType.EMBER: _apply_ember,
    EffectType.REROLL: _apply_reroll,
    EffectType.DIE_MOD: _apply_die_mod,
    EffectType.MIGHT_MOD: _apply_might_mod,
    EffectType.GRANT_KEYWORD: _apply_grant_keyword,
    EffectType.RETURN_TO_HAND: _apply_return_to_hand,
}


def execute_ability(
    state: MatchState,
    caster: DuelSide,
    ability: AbilityBlock,
    *,
    source_fighter: Optional[FighterInstance] = None,
    target_path: Optional[int] = None,
    die: Optional[RolledDie] = None,
    twin_source: bool = False,
) -> None:
    """Execute one ability block, doubling ``amount`` when Twin and a pair is active."""
    amount = ability.amount
    if twin_source and has_pair(state.players[caster].rolled_dice):
        amount *= 2
    handler = EFFECT_HANDLERS[ability.effect]
    handler(state, caster, ability, amount, source_fighter, target_path, die)


def _trigger_card_abilities(
    state: MatchState,
    side: DuelSide,
    card_id: str,
    trigger: Trigger,
    *,
    source_fighter: Optional[FighterInstance] = None,
    die: Optional[RolledDie] = None,
    target_path: Optional[int] = None,
    twin_source: bool = False,
) -> None:
    card = state.card_catalog.get(card_id)
    if card is None:
        return
    pstate = state.players[side]
    for ab in card.abilities:
        if ab.trigger is trigger and die_matches_ability(ab, die, pstate.rolled_dice):
            execute_ability(
                state,
                side,
                ab,
                source_fighter=source_fighter,
                target_path=target_path,
                die=die,
                twin_source=twin_source,
            )


def trigger_abilities(
    state: MatchState,
    side: DuelSide,
    trigger: Trigger,
    *,
    source_fighter: Optional[FighterInstance] = None,
    die: Optional[RolledDie] = None,
    target_path: Optional[int] = None,
) -> None:
    """Fire matching abilities on a single fighter or across a player's board and seals."""
    if source_fighter is not None:
        _trigger_card_abilities(
            state,
            side,
            source_fighter.card_id,
            trigger,
            source_fighter=source_fighter,
            die=die,
            target_path=target_path,
            twin_source=has_keyword(source_fighter.keywords, Keyword.TWIN),
        )
        return

    pstate = state.players[side]
    for path_idx in range(NUM_PATHS):
        fighter = pstate.paths[path_idx]
        if fighter is not None:
            trigger_abilities(state, side, trigger, source_fighter=fighter, die=die)
    for seal in list(pstate.seals):
        _trigger_card_abilities(
            state, side, seal.card_id, trigger, die=die, target_path=seal.target_path
        )
