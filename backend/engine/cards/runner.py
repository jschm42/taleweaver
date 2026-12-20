"""Standalone Talewyrd match runner (independent of GameTurnManager)."""

from __future__ import annotations

import secrets
from typing import Optional

from backend.engine.cards.dice_actions import (
    DICE_ACTION_HANDLERS,
    attack_die_bonus,
    legal_dice_actions,
    roll_one,
)
from backend.engine.cards.dice_errors import RuleViolationError
from backend.engine.cards.dice_price import dice_for_price, pay_dice_price
from backend.engine.cards.dice_sets import build_dice_bag
from backend.engine.cards.effects import (
    allocate_uid,
    append_log,
    check_victory,
    damage_fighter,
    draw_cards,
    execute_ability,
    next_rng,
    trigger_abilities,
)
from backend.engine.cards.models import (
    MAX_EMBER,
    NUM_PATHS,
    OPENING_HAND_SIZE,
    SECOND_SIDE_CARDS,
    SECOND_SIDE_EMBER,
    VARIANT_RULES,
    AbilityBlock,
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
from backend.engine.cards.stance import (
    STANCE_ACTION_HANDLERS,
    end_blocks,
    legal_stance_actions,
    will_attack,
)
from backend.engine.cards.state import (
    DuelAction,
    FighterInstance,
    MatchState,
    PlayerMatchState,
    SealInstance,
)
from backend.engine.cards.targeting import aimed_moves

__all__ = ["DuelRunner", "RuleViolationError", "find_warden_path"]


def _expand_deck(deck: DeckDefinition) -> list[str]:
    cards: list[str] = []
    for entry in deck.cards:
        cards.extend([entry.card_id] * entry.count)
    return cards


def _start_turn(state: MatchState, side: DuelSide) -> None:
    pstate = state.players[side]
    pstate.ember = min(state.round_number, MAX_EMBER)
    if state.round_number == 1 and side is not state.first_side:
        pstate.ember += SECOND_SIDE_EMBER
    pstate.reroll_used = False
    pstate.extra_rerolls = 0
    end_blocks(state, side)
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
    pstate.rolled_dice = [roll_one(state, die) for die in pstate.dice_bag]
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


def find_warden_path(state: MatchState, defender: DuelSide, path: int) -> Optional[int]:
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
        if fighter is None or not will_attack(fighter, state.round_number):
            continue
        planned = fighter.attack_die_index
        die = pstate.rolled_dice[planned] if planned is not None else None
        trigger_abilities(state, side, Trigger.ON_ATTACK, source_fighter=fighter, die=die)
        die_val = attack_die_bonus(fighter, pstate.rolled_dice)
        damage = max(0, fighter.might + fighter.might_bonus + die_val)
        fighter.attack_die_index = None
        if state.phase is TurnPhase.FINISHED:
            return
        if damage == 0 and die is None:
            continue
        _execute_fighter_attack(state, side, enemy, path, fighter, damage, die_val)


def _strike_fighter(
    state: MatchState, side: DuelSide, attacker: FighterInstance, path: int, damage: int
) -> None:
    """The hit of an attack, and what the thorns of its target give back."""
    enemy = side.other()
    target = state.players[enemy].paths[path]
    thorns = keyword_value(target.keywords, Keyword.THORNS) if target else 0
    breakthrough = has_keyword(attacker.keywords, Keyword.BREAKTHROUGH)
    damage_fighter(state, enemy, path, damage, breakthrough=breakthrough, is_attack=True)
    still_there = state.players[side].paths[attacker.path] is attacker
    if thorns and still_there and state.phase is not TurnPhase.FINISHED:
        damage_fighter(state, side, attacker.path, thorns, thorns=True)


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
    if state.players[enemy].paths[path] is not None:
        append_log(
            state,
            "attack",
            f"{fighter.name} attacks path {path + 1} for {damage}.",
            side,
            meta={**base_meta, "target_path": path, "to_vitality": False},
        )
        _strike_fighter(state, side, fighter, path, damage)
        return
    warden_path = find_warden_path(state, enemy, path)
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
        _strike_fighter(state, side, fighter, warden_path, damage)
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
        dice: Optional[list[DieDefinition]] = None,
        first_side: DuelSide = DuelSide.PLAYER,
    ) -> MatchState:
        """Create a match with opening hands and turn 1; both sides roll the same ``dice``."""
        match_seed = seed if seed is not None else secrets.randbits(31)
        bag = dice or build_dice_bag()
        _, starting_vitality = VARIANT_RULES[variant]
        used_ids = {e.card_id for e in player_deck.cards} | {e.card_id for e in opponent_deck.cards}
        snapshot = {cid: catalog[cid].model_copy(deep=True) for cid in used_ids if cid in catalog}

        state = MatchState(
            seed=match_seed,
            variant=variant,
            round_number=1,
            active_side=first_side,
            first_side=first_side,
            players={
                DuelSide.PLAYER: PlayerMatchState(
                    deck_name=player_deck.name,
                    vitality=starting_vitality,
                    max_vitality=starting_vitality,
                    deck=_expand_deck(player_deck),
                    dice_bag=[d.model_copy(deep=True) for d in bag],
                ),
                DuelSide.OPPONENT: PlayerMatchState(
                    deck_name=opponent_deck.name,
                    vitality=starting_vitality,
                    max_vitality=starting_vitality,
                    deck=_expand_deck(opponent_deck),
                    dice_bag=[d.model_copy(deep=True) for d in bag],
                ),
            },
            card_catalog=snapshot,
        )
        rng = next_rng(state)
        rng.shuffle(state.players[DuelSide.PLAYER].deck)
        rng.shuffle(state.players[DuelSide.OPPONENT].deck)
        draw_cards(state, DuelSide.PLAYER, OPENING_HAND_SIZE)
        draw_cards(state, DuelSide.OPPONENT, OPENING_HAND_SIZE)
        second_side = first_side.other()
        extra_cards = SECOND_SIDE_CARDS[variant]
        draw_cards(state, second_side, extra_cards)
        append_log(
            state,
            "start",
            f"Talewyrd {variant.value} duel begins! {first_side.value.capitalize()} goes first; "
            f"{second_side.value} gets {extra_cards} more card{'s' if extra_cards > 1 else ''} and "
            f"{SECOND_SIDE_EMBER} more Ember in the first turn.",
            meta={"first_side": first_side.value},
        )
        _start_turn(state, first_side)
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
        actions: list[DuelAction] = [DuelAction(kind="end_turn")]
        actions.extend(_legal_play_actions(state, side))
        actions.extend(legal_dice_actions(state, side))
        actions.extend(legal_stance_actions(state, side))
        return actions


def _on_play_abilities(card: CardDefinition) -> list[AbilityBlock]:
    return [ab for ab in card.abilities if ab.trigger is Trigger.ON_PLAY]


def _legal_play_actions(state: MatchState, side: DuelSide) -> list[DuelAction]:
    pstate = state.players[side]
    actions: list[DuelAction] = []
    empty_paths: list[Optional[int]] = [i for i, slot in enumerate(pstate.paths) if slot is None]
    for hand_idx, card_id in enumerate(pstate.hand):
        card = state.card_catalog.get(card_id)
        if card is None or card.cost > pstate.ember:
            continue
        options = dice_for_price(card.dice_price, pstate.rolled_dice) if card.dice_price else []
        if options is None:
            continue
        paths = empty_paths if card.kind is CardKind.FIGHTER else [None]
        aimed = card.abilities if card.kind is CardKind.SEAL else _on_play_abilities(card)
        moves = [
            DuelAction(
                kind="play_card",
                hand_index=hand_idx,
                path=path,
                dice=options[: card.dice_price.count] if card.dice_price else [],
                dice_options=options,
            )
            for path in paths
        ]
        for move in moves:
            actions.extend(aimed_moves(state, side, move, aimed))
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
    paid = pay_dice_price(pstate, card, action.dice)
    if card.kind is CardKind.FIGHTER:
        _play_fighter(state, side, action, card, paid)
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
                **paid,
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
            **paid,
        },
    )
    for ab in card.abilities:
        if ab.trigger is Trigger.ON_PLAY:
            execute_ability(state, side, ab, target_path=action.target_path)
    pstate.discard.append(card.id)


def _play_fighter(
    state: MatchState,
    side: DuelSide,
    action: DuelAction,
    card: CardDefinition,
    paid: dict[str, object],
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
            **paid,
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
    if next_side is state.first_side:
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
    **DICE_ACTION_HANDLERS,
    **STANCE_ACTION_HANDLERS,
    "end_turn": _do_end_turn,
    "concede": _do_concede,
}
