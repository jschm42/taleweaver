"""What a player can do with rolled dice: attack, abilities, sacrifice, trade and reroll."""

from __future__ import annotations

from collections.abc import Callable
from typing import Optional

from backend.engine.cards.dice_conditions import die_matches_ability
from backend.engine.cards.dice_errors import RuleViolationError
from backend.engine.cards.effects import (
    execute_ability,
    trigger_abilities,
)
from backend.engine.cards.growth import is_growth
from backend.engine.cards.match_log import append_log, next_rng
from backend.engine.cards.models import (
    MAX_EMBER_TRADES,
    NUM_PATHS,
    AbilityBlock,
    DieDefinition,
    DuelSide,
    Keyword,
    Trigger,
    has_keyword,
)
from backend.engine.cards.state import (
    DuelAction,
    FighterInstance,
    MatchState,
    PlayerMatchState,
    RolledDie,
)
from backend.engine.cards.targeting import aimed_moves

# From this value on an attack die adds 2 damage instead of 1 (mirrored in duelDice.ts).
HIGH_ATTACK_ROLL = 5
# What a die traded for Ember is assigned to.
_TRADED = "ember"


def roll_one(state: MatchState, die: DieDefinition) -> RolledDie:
    face = next_rng(state).choice(die.faces)
    is_star = face == "STAR"
    return RolledDie(
        die_id=die.id,
        name=die.name,
        sides=die.sides,
        raw_value=face,
        is_star=is_star,
        resolved_value=None if is_star else int(face),
    )


def resolve_star(die: RolledDie, star_value: Optional[int]) -> int:
    if not die.is_star:
        return die.effective_value()
    if star_value is None or star_value < 1 or star_value > die.sides:
        raise RuleViolationError(
            f"Star die '{die.name}' requires a chosen value between 1 and {die.sides}."
        )
    die.resolved_value = star_value
    return star_value


def attack_die_bonus(fighter: FighterInstance, dice: list[RolledDie]) -> int:
    """Damage the planned attack die adds: 1, or 2 for a high roll; Lucky adds one more."""
    if fighter.attack_die_index is None:
        return 0
    is_high = dice[fighter.attack_die_index].effective_value() >= HIGH_ATTACK_ROLL
    bonus = 2 if is_high else 1
    return bonus + 1 if has_keyword(fighter.keywords, Keyword.LUCKY) else bonus


def is_fighter_ready(fighter: FighterInstance, round_number: int) -> bool:
    """Fighters act from the round after they were played, Swift ones at once."""
    return fighter.played_on_round < round_number or has_keyword(fighter.keywords, Keyword.SWIFT)


def can_fighter_attack_now(fighter: FighterInstance, round_number: int) -> bool:
    return (
        fighter.attack_die_index is None
        and not fighter.blocking
        and is_fighter_ready(fighter, round_number)
    )


def _require_unassigned_die(state: MatchState, die_index: Optional[int]) -> tuple[int, RolledDie]:
    pstate = state.players[state.active_side]
    if die_index is None or not (0 <= die_index < len(pstate.rolled_dice)):
        raise RuleViolationError("Invalid die index.")
    die = pstate.rolled_dice[die_index]
    if die.assigned_to is not None:
        raise RuleViolationError("That die has already been used this turn.")
    return die_index, die


def _do_assign_die_attack(state: MatchState, action: DuelAction) -> None:
    side = state.active_side
    pstate = state.players[side]
    die_idx, die = _require_unassigned_die(state, action.die_index)
    if action.path is None or not (0 <= action.path < NUM_PATHS):
        raise RuleViolationError("Invalid path for attack die.")
    fighter = pstate.paths[action.path]
    if fighter is None:
        raise RuleViolationError("No fighter stands on that path.")
    if not can_fighter_attack_now(fighter, state.round_number):
        raise RuleViolationError(f"{fighter.name} cannot take an attack die right now.")
    val = resolve_star(die, action.star_value)
    die.assigned_to = f"attack:{fighter.uid}"
    fighter.attack_die_index = die_idx
    append_log(
        state,
        "assign",
        f"Assigns die ({val}) to {fighter.name} to attack.",
        side,
        meta={
            "side": side.value,
            "path": action.path,
            "fighter_uid": fighter.uid,
            "die_index": die_idx,
            "value": val,
            "is_star": die.is_star,
        },
    )
    trigger_abilities(
        state, side, Trigger.ON_DIE_ASSIGNED, source_fighter=fighter, die=die, target_path=None
    )


def _do_assign_die_ability(state: MatchState, action: DuelAction) -> None:
    side = state.active_side
    pstate = state.players[side]
    die_idx, die = _require_unassigned_die(state, action.die_index)
    fighter = next((f for f in pstate.paths if f and f.uid == action.fighter_uid), None)
    if fighter is None:
        raise RuleViolationError("Ability fighter not found.")
    card = state.card_catalog.get(fighter.card_id)
    if (
        card is None
        or action.ability_index is None
        or not (0 <= action.ability_index < len(card.abilities))
    ):
        raise RuleViolationError("Invalid ability selection.")
    ability = card.abilities[action.ability_index]
    if ability.trigger is not Trigger.ON_DIE_ASSIGNED:
        raise RuleViolationError("That ability cannot be activated by assigning a die.")
    val = resolve_star(die, action.star_value)
    if not die_matches_ability(ability, die, pstate.rolled_dice):
        raise RuleViolationError(f"Die value ({val}) does not meet the ability condition.")
    die.assigned_to = f"ability:{fighter.uid}:{action.ability_index}"
    append_log(
        state,
        "ability",
        f"Spends die ({val}) for {fighter.name}'s ability.",
        side,
        meta={
            "side": side.value,
            "path": fighter.path,
            "fighter_uid": fighter.uid,
            "die_index": die_idx,
            "value": val,
            "effect": ability.effect.value,
        },
    )
    execute_ability(
        state,
        side,
        ability,
        source_fighter=fighter,
        target_path=action.target_path,
        target_seal=action.target_seal,
        die=die,
        twin_source=has_keyword(fighter.keywords, Keyword.TWIN),
    )


def _sacrifice_ability(
    state: MatchState, fighter: FighterInstance, ability_index: Optional[int]
) -> AbilityBlock:
    card = state.card_catalog.get(fighter.card_id)
    if card is None or ability_index is None or not (0 <= ability_index < len(card.abilities)):
        raise RuleViolationError("Invalid ability selection.")
    ability = card.abilities[ability_index]
    if ability.trigger is not Trigger.ON_SACRIFICE:
        raise RuleViolationError("That ability takes no sacrificed dice.")
    return ability


def _do_sacrifice_dice(state: MatchState, action: DuelAction) -> None:
    side = state.active_side
    pstate = state.players[side]
    fighter = next((f for f in pstate.paths if f and f.uid == action.fighter_uid), None)
    if fighter is None:
        raise RuleViolationError("Ability fighter not found.")
    ability = _sacrifice_ability(state, fighter, action.ability_index)
    grows = is_growth(ability)
    if not grows and fighter.sacrifice_round == state.round_number:
        raise RuleViolationError(f"{fighter.name} has already taken a sacrifice this round.")
    if not is_fighter_ready(fighter, state.round_number):
        raise RuleViolationError(f"{fighter.name} cannot take a sacrifice in its first round.")
    cost = ability.dice_cost or 1
    if len(action.dice) != cost or len(set(action.dice)) != cost:
        raise RuleViolationError(f"This ability needs {cost} different dice.")
    for die_index in action.dice:
        _, die = _require_unassigned_die(state, die_index)
        die.assigned_to = f"sacrifice:{fighter.uid}:{action.ability_index}"
    if not grows:
        fighter.sacrifice_round = state.round_number
    noun = "die" if cost == 1 else "dice"
    append_log(
        state,
        "sacrifice",
        f"Sacrifices {cost} {noun} for {fighter.name}'s ability.",
        side,
        meta={
            "side": side.value,
            "path": fighter.path,
            "fighter_uid": fighter.uid,
            "die_indices": list(action.dice),
            "effect": ability.effect.value,
        },
    )
    execute_ability(
        state,
        side,
        ability,
        source_fighter=fighter,
        target_path=action.target_path,
        target_seal=action.target_seal,
    )


def _can_trade_for_ember(pstate: PlayerMatchState) -> bool:
    traded = sum(die.assigned_to == _TRADED for die in pstate.rolled_dice)
    return traded < MAX_EMBER_TRADES


def _do_trade_die_ember(state: MatchState, action: DuelAction) -> None:
    side = state.active_side
    pstate = state.players[side]
    die_idx, die = _require_unassigned_die(state, action.die_index)
    if not _can_trade_for_ember(pstate):
        raise RuleViolationError("You have already traded a die for Ember this turn.")
    die.assigned_to = _TRADED
    pstate.ember += 1
    append_log(
        state,
        "ember",
        f"Trades {die.name} for +1 Ember.",
        side,
        meta={
            "side": side.value,
            "amount": 1,
            "ember": pstate.ember,
            "source": "die_trade",
            "die_index": die_idx,
        },
    )


def _do_reroll_die(state: MatchState, action: DuelAction) -> None:
    side = state.active_side
    pstate = state.players[side]
    die_idx, old_die = _require_unassigned_die(state, action.die_index)
    if pstate.reroll_used and pstate.extra_rerolls <= 0:
        raise RuleViolationError("You have already rerolled a die this turn.")
    if pstate.ember < 1:
        raise RuleViolationError("Rerolling a die costs 1 Ember.")
    pstate.ember -= 1
    if pstate.reroll_used:
        pstate.extra_rerolls -= 1
    else:
        pstate.reroll_used = True
    die_def = pstate.dice_bag[die_idx]
    new_die = roll_one(state, die_def)
    pstate.rolled_dice[die_idx] = new_die
    append_log(
        state,
        "reroll",
        f"Rerolls {old_die.name} into {new_die.raw_value} for 1 Ember.",
        side,
        meta={
            "side": side.value,
            "die_index": die_idx,
            "sides": new_die.sides,
            "value": new_die.raw_value,
            "is_star": new_die.is_star,
            "ember": pstate.ember,
        },
    )
    if new_die.is_star:
        trigger_abilities(state, side, Trigger.ON_STAR_ROLLED, die=new_die)


DICE_ACTION_HANDLERS: dict[str, Callable[[MatchState, DuelAction], None]] = {
    "assign_die_attack": _do_assign_die_attack,
    "assign_die_ability": _do_assign_die_ability,
    "sacrifice_dice": _do_sacrifice_dice,
    "trade_die_ember": _do_trade_die_ember,
    "reroll_die": _do_reroll_die,
}


def _die_strength(die: RolledDie) -> int:
    return die.sides if die.is_star else die.effective_value()


def _value_for_ability(ability: AbilityBlock, dice: list[RolledDie], die_idx: int) -> Optional[int]:
    """The highest value with which the die fires ``ability``; a star may count as any."""
    die = dice[die_idx]
    values = range(die.sides, 0, -1) if die.is_star else (die.effective_value(),)
    for value in values:
        shown = die.model_copy(update={"resolved_value": value})
        if die_matches_ability(ability, shown, [*dice[:die_idx], shown, *dice[die_idx + 1 :]]):
            return value
    return None


def _legal_ability_die_actions(state: MatchState, side: DuelSide, die_idx: int) -> list[DuelAction]:
    pstate = state.players[side]
    is_star = pstate.rolled_dice[die_idx].is_star
    actions: list[DuelAction] = []
    for fighter in pstate.paths:
        card = state.card_catalog.get(fighter.card_id) if fighter else None
        if fighter is None or card is None:
            continue
        for ab_idx, ability in enumerate(card.abilities):
            if ability.trigger is not Trigger.ON_DIE_ASSIGNED:
                continue
            value = _value_for_ability(ability, pstate.rolled_dice, die_idx)
            if value is None:
                continue
            move = DuelAction(
                kind="assign_die_ability",
                die_index=die_idx,
                fighter_uid=fighter.uid,
                ability_index=ab_idx,
                star_value=value if is_star else None,
            )
            actions.extend(aimed_moves(state, side, move, [ability]))
    return actions


def _legal_attack_actions(
    state: MatchState, side: DuelSide, die_idx: int, star_val: Optional[int]
) -> list[DuelAction]:
    return [
        DuelAction(
            kind="assign_die_attack",
            die_index=die_idx,
            path=fighter.path,
            star_value=star_val,
        )
        for fighter in state.players[side].paths
        if fighter is not None and can_fighter_attack_now(fighter, state.round_number)
    ]


def _legal_sacrifice_actions(
    state: MatchState, side: DuelSide, weakest_first: list[int]
) -> list[DuelAction]:
    """The moves of every ability, paid with the weakest dice: the faces make no difference."""
    actions: list[DuelAction] = []
    for fighter in state.players[side].paths:
        card = state.card_catalog.get(fighter.card_id) if fighter else None
        if fighter is None or card is None or not is_fighter_ready(fighter, state.round_number):
            continue
        for ab_idx, ab in enumerate(card.abilities):
            if ab.trigger is not Trigger.ON_SACRIFICE or (ab.dice_cost or 1) > len(weakest_first):
                continue
            if fighter.sacrifice_round == state.round_number and not is_growth(ab):
                continue
            move = DuelAction(
                kind="sacrifice_dice",
                fighter_uid=fighter.uid,
                ability_index=ab_idx,
                dice=weakest_first[: ab.dice_cost or 1],
            )
            actions.extend(aimed_moves(state, side, move, [ab]))
    return actions


def legal_dice_actions(state: MatchState, side: DuelSide) -> list[DuelAction]:
    """Everything the unused dice of ``side`` can do now, weakest die first."""
    pstate = state.players[side]
    unused = [i for i, die in enumerate(pstate.rolled_dice) if die.assigned_to is None]
    unused.sort(key=lambda index: _die_strength(pstate.rolled_dice[index]))
    actions = _legal_sacrifice_actions(state, side, unused)
    can_reroll = (not pstate.reroll_used or pstate.extra_rerolls > 0) and pstate.ember >= 1
    can_trade = _can_trade_for_ember(pstate)
    for die_idx in unused:
        die = pstate.rolled_dice[die_idx]
        star_val = die.sides if die.is_star else None
        if can_trade:
            actions.append(DuelAction(kind="trade_die_ember", die_index=die_idx))
        if can_reroll:
            actions.append(DuelAction(kind="reroll_die", die_index=die_idx))
        actions.extend(_legal_attack_actions(state, side, die_idx, star_val))
        actions.extend(_legal_ability_die_actions(state, side, die_idx))
    return actions
