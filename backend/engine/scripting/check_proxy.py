"""Checks for scripts: ``tw.checks.roll(stat, difficulty, reason=...)``, shown to the player.

The roll happens inside the script, so the result is there at once. ``check_ops`` tells the
changeset appliers that a die forced with ``/debug dice`` was used up (``apply_check_ops``).
"""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any

from backend.engine.checks.core import CheckOdds, CheckOutcome, odds_for
from backend.engine.checks.messages import check_message
from backend.engine.checks.spec import normalize_check, settle_bonuses, spec_bonuses
from backend.engine.checks.state import CHECKS_KEY

_FORCED_USED = "forced_used"


def checks_view(attributes: dict[str, Any], entity_states: Any) -> dict[str, Any]:
    """What ``GameContext(checks=...)`` needs: effective attributes and the forced die."""
    record = (entity_states or {}).get(CHECKS_KEY) or {}
    return {"attributes": attributes, "forced": record.get("forced")}


def apply_check_ops(entity_states: dict[str, Any], ops: list[dict[str, Any]]) -> None:
    """Replays the check operations of a changeset on the session state."""
    record = dict(entity_states.get(CHECKS_KEY) or {})
    if not any(op.get("op") == _FORCED_USED for op in ops) or "forced" not in record:
        return
    del record["forced"]
    entity_states.pop(CHECKS_KEY)
    if record:
        entity_states[CHECKS_KEY] = record


class ChecksProxy:
    """Safe proxy exposed to scripts as ``tw.checks``."""

    def __init__(
        self,
        changeset: Any,
        view: dict[str, Any] | None,
        read_attribute: Callable[[str, int], Any],
        context: Any,
    ):
        self._changeset = changeset
        self._view = dict(view or {})
        self._read_attribute = read_attribute
        self._context = context

    def _odds(
        self, stat: Any, difficulty: Any, bonuses: Any, reason: Any = ""
    ) -> tuple[CheckOdds, str]:
        raw = {"stat": stat or "dexterity", "difficulty": difficulty, "bonuses": bonuses}
        check = settle_bonuses(normalize_check({**raw, "reason": reason}) or {}, self._context)
        known = self._view.get("attributes") or {}
        name = check["stat"]
        attributes = {name: known.get(name) or self._read_attribute(name, 10)}
        return odds_for(attributes, name, check["difficulty"], spec_bonuses(check)), check["reason"]

    def _die(self) -> int:
        forced = self._view.pop("forced", None)
        if isinstance(forced, int) and 1 <= forced <= 20:
            self._changeset.check_ops.append({"op": _FORCED_USED})
            return forced
        return random.randint(1, 20)

    def roll(
        self, stat: str, difficulty: str = "medium", reason: str = "", bonuses: Any = None
    ) -> dict[str, Any]:
        """Rolls a check, shows it to the player and returns its result."""
        odds, text = self._odds(stat, difficulty, bonuses, reason)
        outcome = CheckOutcome(odds, self._die(), text)
        self._changeset.system_messages.append(check_message(outcome))
        return outcome.as_dict()

    def chance(self, stat: str, difficulty: str = "medium", bonuses: Any = None) -> int:
        """The chance of a full success in percent, without rolling."""
        return self._odds(stat, difficulty, bonuses)[0].chance
