"""Standalone Talewyrd match runner (independent of GameTurnManager)."""

from __future__ import annotations

import secrets
from typing import Optional

from backend.engine.cards.effects import (
    allocate_uid,
    append_log,
    check_victory,
    damage_fighter,
    die_matches_ability,
    draw_cards,
    execute_ability,
    next_rng,
    trigger_abilities,
)
from backend.engine.cards.models import (
    MAX_EMBER,
    NUM_PATHS,
    OPENING_HAND_SIZE,
    VARIANT_RULES,
    CardDefinition,
    CardKind,
    DeckDefinition,
    DieDefinition,
    DuelSide,
    Keyword,
    RulesVariant,
    Trigger,
    TurnPhase,
    has_keyword,
    keyword_value,
)
from backend.engine.cards.state import (
    DuelAction,
    FighterInstance,
    MatchState,
    PlayerMatchState,
    RolledDie,
    SealInstance,
)


class RuleViolationError(ValueError):
    """Raised when an attempted action breaks Talewyrd game rules."""


def _expand_deck(deck: DeckDefinition) -> list[str]:
    cards: list[str] = []
    for entry in deck.cards:
        cards.extend([entry.card_id] * entry.count)
    return cards


def _roll_one(state: MatchState, die: DieDefinition) -> RolledDie:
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


def _start_turn(state: MatchState, side: DuelSide) -> None:
    pstate = state.players[side]
    pstate.ember = min(state.round_number, MAX_EMBER)
    pstate.reroll_used = False
    pstate.extra_rerolls = 0
    append_log(
        state,
        "turn_start",
        f"Round {state.round_number}: {side.value.capitalize()}'s turn.",
        side,
        meta={
            "side": side.value,
            "round_number": state.round_number,
            "ember": pstate.ember,
        },
    )
    draw_cards(state, side, 1)
    if state.phase is TurnPhase.FINISHED:
        return
    pstate.rolled_dice = [_roll_one(state, die) for die in pstate.dice_bag]
    append_log(
        state,
        "roll",
        f"{side.value.capitalize()} rolls {len(pstate.rolled_dice)} dice.",
        side,
        meta={
            "side": side.value,
            "dice": [
                {"sides": d.sides, "raw_value": d.raw_value, "is_star": d.is_star}
                for d in pstate.rolled_dice
            ],
        },
    )
    star_dice = [die for die in pstate.rolled_dice if die.is_star]
    trigger_abilities(state, side, Trigger.ON_TURN_START)
    for star in star_dice:
        trigger_abilities(state, side, Trigger.ON_STAR_ROLLED, die=star)
    check_victory(state)


def _resolve_star(die: RolledDie, star_value: Optional[int]) -> int:
    if not die.is_star:
        return die.effective_value()
    if star_value is None or star_value < 1 or star_value > die.sides:
        raise RuleViolationError(
            f"Star die '{die.name}' requires a chosen value between 1 and {die.sides}."
        )
    die.resolved_value = star_value
    return star_value


def _fighter_attack_die(fighter: FighterInstance, state: MatchState, side: DuelSide) -> int:
    if fighter.attack_die_index is None:
        return 0
    die = state.players[side].rolled_dice[fighter.attack_die_index]
    value = die.effective_value()
    if has_keyword(fighter.keywords, Keyword.LUCKY):
        value = min(die.sides, value + 1)
    return value


def _find_warden_path(state: MatchState, defender: DuelSide, path: int) -> Optional[int]:
    for neighbor in (path - 1, path + 1):
        if 0 <= neighbor < NUM_PATHS:
            candidate = state.players[defender].paths[neighbor]
            if candidate is not None and has_keyword(candidate.keywords, Keyword.WARDEN):
                return neighbor
    return None


def _resolve_attacks(state: MatchState, side: DuelSide) -> None:
    enemy = side.other()
    pstate = state.players[side]
    for path in range(NUM_PATHS):
        fighter = pstate.paths[path]
        if fighter is None or fighter.attack_die_index is None:
            continue
        die = pstate.rolled_dice[fighter.attack_die_index]
        trigger_abilities(state, side, Trigger.ON_ATTACK, source_fighter=fighter, die=die)
        die_val = _fighter_attack_die(fighter, state, side)
        damage = max(0, fighter.might + fighter.might_bonus + die_val)
        fighter.attack_die_index = None
        if state.phase is TurnPhase.FINISHED:
            return
        _execute_fighter_attack(state, side, enemy, path, fighter, damage, die_val)


def _execute_fighter_attack(
    state: MatchState,
    side: DuelSide,
    enemy: DuelSide,
    path: int,
    fighter: FighterInstance,
    damage: int,
    die_val: int,
) -> None:
    base_meta: dict[str, object] = {
        "attacker_side": side.value,
        "attacker_path": path,
        "attacker_uid": fighter.uid,
        "attacker_name": fighter.name,
        "target_side": enemy.value,
        "amount": damage,
        "die_value": die_val,
    }
    breakthrough = has_keyword(fighter.keywords, Keyword.BREAKTHROUGH)
    if state.players[enemy].paths[path] is not None:
        append_log(
            state,
            "attack",
            f"{fighter.name} attacks path {path + 1} for {damage}.",
            side,
            meta={**base_meta, "target_path": path, "to_vitality": False},
        )
        damage_fighter(state, enemy, path, damage, breakthrough=breakthrough)
        return
    warden_path = _find_warden_path(state, enemy, path)
    if warden_path is not None:
        append_log(
            state,
            "intercept",
            f"Warden intercepts on path {warden_path + 1}!",
            enemy,
            meta={
                "warden_side": enemy.value,
                "warden_path": warden_path,
                "attacked_path": path,
            },
        )
        append_log(
            state,
            "attack",
            f"{fighter.name} strikes the intercepting Warden for {damage}.",
            side,
            meta={
                **base_meta,
                "target_path": warden_path,
                "to_vitality": False,
                "intercepted": True,
            },
        )
        damage_fighter(state, enemy, warden_path, damage, breakthrough=breakthrough)
        return
    state.players[enemy].vitality -= damage
    append_log(
        state,
        "attack",
        f"{fighter.name} strikes {enemy.value} Vitality for {damage}.",
        side,
        meta={
            **base_meta,
            "target_path": None,
            "to_vitality": True,
            "vitality_after": state.players[enemy].vitality,
        },
    )
    check_victory(state)


def _tick_seals(state: MatchState, side: DuelSide) -> None:
    remaining: list[SealInstance] = []
    pstate = state.players[side]
    for seal in pstate.seals:
        if seal.remaining_turns is None:
            remaining.append(seal)
            continue
        seal.remaining_turns -= 1
        if seal.remaining_turns > 0:
            remaining.append(seal)
        else:
            pstate.discard.append(seal.card_id)
            append_log(
                state,
                "seal_expire",
                f"{seal.name} fades away.",
                side,
                meta={"side": side.value, "uid": seal.uid, "name": seal.name},
            )
    pstate.seals = remaining


def _can_fighter_attack_now(fighter: FighterInstance, round_number: int) -> bool:
    if fighter.attack_die_index is not None:
        return False
    return fighter.played_on_round < round_number or has_keyword(fighter.keywords, Keyword.SWIFT)


class DuelRunner:
    """Stateless rules engine that creates matches, lists legal moves, and applies actions."""

    def start_match(
        self,
        player_deck: DeckDefinition,
        opponent_deck: DeckDefinition,
        catalog: dict[str, CardDefinition],
        *,
        variant: RulesVariant = RulesVariant.STANDARD,
        seed: Optional[int] = None,
    ) -> MatchState:
        """Create and initialize a new match state with opening hands and turn 1."""
        match_seed = seed if seed is not None else secrets.randbits(31)
        _, starting_vitality = VARIANT_RULES[variant]
        used_ids = {e.card_id for e in player_deck.cards} | {e.card_id for e in opponent_deck.cards}
        snapshot = {cid: catalog[cid].model_copy(deep=True) for cid in used_ids if cid in catalog}

        state = MatchState(
            seed=match_seed,
            variant=variant,
            round_number=1,
            active_side=DuelSide.PLAYER,
            players={
                DuelSide.PLAYER: PlayerMatchState(
                    deck_name=player_deck.name,
                    vitality=starting_vitality,
                    max_vitality=starting_vitality,
                    deck=_expand_deck(player_deck),
                    dice_bag=[d.model_copy(deep=True) for d in player_deck.dice_bag],
                ),
                DuelSide.OPPONENT: PlayerMatchState(
                    deck_name=opponent_deck.name,
                    vitality=starting_vitality,
                    max_vitality=starting_vitality,
                    deck=_expand_deck(opponent_deck),
                    dice_bag=[d.model_copy(deep=True) for d in opponent_deck.dice_bag],
                ),
            },
            card_catalog=snapshot,
        )
        rng = next_rng(state)
        rng.shuffle(state.players[DuelSide.PLAYER].deck)
        rng.shuffle(state.players[DuelSide.OPPONENT].deck)
        draw_cards(state, DuelSide.PLAYER, OPENING_HAND_SIZE)
        draw_cards(state, DuelSide.OPPONENT, OPENING_HAND_SIZE)
        append_log(state, "start", f"Talewyrd {variant.value} duel begins!")
        _start_turn(state, DuelSide.PLAYER)
        return state

    def apply_action(self, state: MatchState, action: DuelAction) -> MatchState:
        """Apply one validated action to a copy of ``state`` and return the updated state."""
        nxt = state.model_copy(deep=True)
        if nxt.phase is TurnPhase.FINISHED:
            raise RuleViolationError("The duel is already finished.")
        handler = _ACTION_HANDLERS.get(action.kind)
        if handler is None:
            raise RuleViolationError(f"Unsupported action '{action.kind}'.")
        handler(nxt, action)
        return nxt

    def legal_actions(self, state: MatchState) -> list[DuelAction]:
        """Return a deterministic list of legal actions for the active side."""
        if state.phase is TurnPhase.FINISHED:
            return []
        side = state.active_side
        pstate = state.players[side]
        actions: list[DuelAction] = [DuelAction(kind="end_turn")]
        actions.extend(_legal_play_actions(state, side))
        unassigned = [i for i, die in enumerate(pstate.rolled_dice) if die.assigned_to is None]
        for die_idx in unassigned:
            die = pstate.rolled_dice[die_idx]
            star_val = die.sides if die.is_star else None
            actions.append(DuelAction(kind="trade_die_ember", die_index=die_idx))
            if (not pstate.reroll_used or pstate.extra_rerolls > 0) and pstate.ember >= 1:
                actions.append(DuelAction(kind="reroll_die", die_index=die_idx))
            for path in range(NUM_PATHS):
                fighter = pstate.paths[path]
                if fighter is not None and _can_fighter_attack_now(fighter, state.round_number):
                    actions.append(
                        DuelAction(
                            kind="assign_die_attack",
                            die_index=die_idx,
                            path=path,
                            star_value=star_val,
                        )
                    )
            actions.extend(_legal_ability_die_actions(state, side, die_idx, star_val))
        return actions


def _legal_play_actions(state: MatchState, side: DuelSide) -> list[DuelAction]:
    pstate = state.players[side]
    actions: list[DuelAction] = []
    empty_paths = [i for i, slot in enumerate(pstate.paths) if slot is None]
    for hand_idx, card_id in enumerate(pstate.hand):
        card = state.card_catalog.get(card_id)
        if card is None or card.cost > pstate.ember:
            continue
        if card.kind is CardKind.FIGHTER:
            for path in empty_paths:
                actions.append(DuelAction(kind="play_card", hand_index=hand_idx, path=path))
            continue
        actions.append(DuelAction(kind="play_card", hand_index=hand_idx))
    return actions


def _legal_ability_die_actions(
    state: MatchState, side: DuelSide, die_idx: int, star_val: Optional[int]
) -> list[DuelAction]:
    pstate = state.players[side]
    die = pstate.rolled_dice[die_idx].model_copy(deep=True)
    if die.is_star and star_val is not None:
        die.resolved_value = star_val
    actions: list[DuelAction] = []
    for fighter in pstate.paths:
        if fighter is None:
            continue
        card = state.card_catalog.get(fighter.card_id)
        if card is None:
            continue
        for ab_idx, ab in enumerate(card.abilities):
            if ab.trigger is Trigger.ON_DIE_ASSIGNED and die_matches_ability(
                ab, die, pstate.rolled_dice
            ):
                actions.append(
                    DuelAction(
                        kind="assign_die_ability",
                        die_index=die_idx,
                        fighter_uid=fighter.uid,
                        ability_index=ab_idx,
                        star_value=star_val,
                    )
                )
    return actions


def _do_play_card(state: MatchState, action: DuelAction) -> None:
    side = state.active_side
    pstate = state.players[side]
    if action.hand_index is None or not (0 <= action.hand_index < len(pstate.hand)):
        raise RuleViolationError("Invalid hand index.")
    card_id = pstate.hand[action.hand_index]
    card = state.card_catalog.get(card_id)
    if card is None:
        raise RuleViolationError("Card definition not found.")
    if card.cost > pstate.ember:
        raise RuleViolationError(f"Not enough Ember to play '{card.name}'.")
    if card.kind is CardKind.FIGHTER:
        _play_fighter(state, side, action, card)
        return
    pstate.hand.pop(action.hand_index)
    pstate.ember -= card.cost
    if card.kind is CardKind.SEAL:
        seal = SealInstance(
            uid=allocate_uid(state, "s"),
            card_id=card.id,
            name=card.name,
            remaining_turns=card.duration,
            target_path=action.target_path,
        )
        pstate.seals.append(seal)
        append_log(
            state,
            "play",
            f"{side.value.capitalize()} plays seal {card.name}.",
            side,
            meta={
                "side": side.value,
                "card_id": card.id,
                "card_kind": "SEAL",
                "card_name": card.name,
                "uid": seal.uid,
                "remaining_turns": seal.remaining_turns,
            },
        )
        for ab in card.abilities:
            if ab.trigger is Trigger.ON_PLAY:
                execute_ability(state, side, ab, target_path=action.target_path)
        return
    append_log(
        state,
        "play",
        f"{side.value.capitalize()} casts {card.name}.",
        side,
        meta={
            "side": side.value,
            "card_id": card.id,
            "card_kind": "TRICK",
            "card_name": card.name,
        },
    )
    for ab in card.abilities:
        if ab.trigger is Trigger.ON_PLAY:
            execute_ability(state, side, ab, target_path=action.target_path)
    pstate.discard.append(card.id)


def _play_fighter(
    state: MatchState, side: DuelSide, action: DuelAction, card: CardDefinition
) -> None:
    pstate = state.players[side]
    if action.path is None or not (0 <= action.path < NUM_PATHS):
        raise RuleViolationError("Fighters must be placed on path 0, 1, or 2.")
    if pstate.paths[action.path] is not None:
        raise RuleViolationError("That path is already occupied.")
    if action.hand_index is None:
        raise RuleViolationError("Invalid hand index.")
    pstate.hand.pop(action.hand_index)
    pstate.ember -= card.cost
    fighter = FighterInstance(
        uid=allocate_uid(state, "f"),
        card_id=card.id,
        name=card.name,
        path=action.path,
        might=card.might,
        endurance=card.endurance,
        max_endurance=card.endurance,
        keywords=list(card.keywords),
        played_on_round=state.round_number,
    )
    pstate.paths[action.path] = fighter
    append_log(
        state,
        "play",
        f"{side.value.capitalize()} summons {card.name} on path {action.path + 1}.",
        side,
        meta={
            "side": side.value,
            "card_id": card.id,
            "card_kind": "FIGHTER",
            "card_name": card.name,
            "path": action.path,
            "uid": fighter.uid,
            "might": fighter.might,
            "endurance": fighter.endurance,
            "keywords": list(fighter.keywords),
        },
    )
    _apply_spark(state, side, action.path, action.target_path, fighter)
    trigger_abilities(
        state, side, Trigger.ON_PLAY, source_fighter=fighter, target_path=action.target_path
    )


def _apply_spark(
    state: MatchState,
    side: DuelSide,
    source_path: int,
    target_path: Optional[int],
    fighter: FighterInstance,
) -> None:
    spark = keyword_value(fighter.keywords, Keyword.SPARK)
    if spark <= 0:
        return
    enemy = side.other()
    hit_path: Optional[int] = None
    if target_path is not None and state.players[enemy].paths[target_path] is not None:
        hit_path = target_path
    elif state.players[enemy].paths[source_path] is not None:
        hit_path = source_path
    if hit_path is not None:
        append_log(
            state,
            "spark",
            f"Spark hits path {hit_path + 1} for {spark}.",
            side,
            meta={
                "source_side": side.value,
                "source_path": source_path,
                "target_side": enemy.value,
                "target_path": hit_path,
                "to_vitality": False,
                "amount": spark,
            },
        )
        damage_fighter(state, enemy, hit_path, spark)
        return
    state.players[enemy].vitality -= spark
    append_log(
        state,
        "spark",
        f"Spark deals {spark} damage to {enemy.value}.",
        side,
        meta={
            "source_side": side.value,
            "source_path": source_path,
            "target_side": enemy.value,
            "target_path": None,
            "to_vitality": True,
            "amount": spark,
            "vitality_after": state.players[enemy].vitality,
        },
    )
    check_victory(state)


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
    if not _can_fighter_attack_now(fighter, state.round_number):
        raise RuleViolationError(f"{fighter.name} cannot take an attack die right now.")
    val = _resolve_star(die, action.star_value)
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
    val = _resolve_star(die, action.star_value)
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
        die=die,
        twin_source=has_keyword(fighter.keywords, Keyword.TWIN),
    )


def _do_trade_die_ember(state: MatchState, action: DuelAction) -> None:
    side = state.active_side
    pstate = state.players[side]
    die_idx, die = _require_unassigned_die(state, action.die_index)
    die.assigned_to = "ember"
    pstate.ember += 1
    append_log(
        state,
        "ember",
        f"Trades {die.name} for +1 Ember.",
        side,
        meta={"side": side.value, "amount": 1, "source": "die_trade", "die_index": die_idx},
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
    new_die = _roll_one(state, die_def)
    pstate.rolled_dice[die_idx] = new_die
    append_log(
        state,
        "reroll",
        f"Rerolls {old_die.name} into {new_die.raw_value}.",
        side,
        meta={
            "side": side.value,
            "die_index": die_idx,
            "sides": new_die.sides,
            "value": new_die.raw_value,
            "is_star": new_die.is_star,
        },
    )
    if new_die.is_star:
        trigger_abilities(state, side, Trigger.ON_STAR_ROLLED, die=new_die)


def _do_end_turn(state: MatchState, _action: DuelAction) -> None:
    side = state.active_side
    _resolve_attacks(state, side)
    if state.phase is TurnPhase.FINISHED:
        return
    trigger_abilities(state, side, Trigger.ON_TURN_END)
    _tick_seals(state, side)
    pstate = state.players[side]
    pstate.rolled_dice = []
    pstate.ember = 0
    pstate.reroll_used = False
    pstate.extra_rerolls = 0
    if check_victory(state):
        return
    next_side = side.other()
    state.active_side = next_side
    if next_side is DuelSide.PLAYER:
        state.round_number += 1
    _start_turn(state, next_side)


def _do_concede(state: MatchState, _action: DuelAction) -> None:
    winner = state.active_side.other()
    state.winner = winner
    state.phase = TurnPhase.FINISHED
    append_log(
        state,
        "concede",
        f"{state.active_side.value.capitalize()} concedes.",
        state.active_side,
        meta={"winner": winner.value},
    )


_ACTION_HANDLERS = {
    "play_card": _do_play_card,
    "assign_die_attack": _do_assign_die_attack,
    "assign_die_ability": _do_assign_die_ability,
    "trade_die_ember": _do_trade_die_ember,
    "reroll_die": _do_reroll_die,
    "end_turn": _do_end_turn,
    "concede": _do_concede,
}
