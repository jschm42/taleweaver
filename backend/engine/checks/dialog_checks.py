"""Checks on the options of a choice dialog (``tw.dialog.choose`` and ``tw.dialog.tree``).

The player sees attribute, level and chance next to the answer before choosing. An answer whose
check failed is locked until something changed; it never locks the last way out of a dialog.
"""

from __future__ import annotations

import hashlib
from typing import Any

from backend.engine.attitudes.core import attitude_bonus, attitude_npc_id, strain_attitude
from backend.engine.checks.core import NARROW, CheckOdds, CheckOutcome, odds_for
from backend.engine.checks.hero import hero_attributes
from backend.engine.checks.spec import spec_bonuses
from backend.engine.checks.state import has_failed, remember_failure, roll_die, situation
from backend.engine.scripting.dialog import client_dialog, pending_dialog


class DialogChecks:
    """The checks of the open dialog for one hero in one session."""

    def __init__(self, adventure: Any, state: Any, avatar: Any):
        self._state = state
        self._avatar = avatar
        self._attributes = hero_attributes(adventure, state, avatar)

    def _npc_id(self, dialog: dict[str, Any], check: dict[str, Any]) -> str:
        """Whose attitude counts: the check's own NPC, else the one who speaks."""
        return attitude_npc_id(self._state.entity_states, check.get("npc") or dialog.get("speaker"))

    def odds(self, dialog: dict[str, Any], check: dict[str, Any]) -> CheckOdds:
        attitude = attitude_bonus(self._state.entity_states, self._npc_id(dialog, check))
        bonuses = (*spec_bonuses(check), *attitude)
        return odds_for(self._attributes, check.get("stat"), check.get("difficulty"), bonuses)

    def strain(self, dialog: dict[str, Any], option: dict[str, Any], outcome: CheckOutcome) -> str:
        """A narrow success costs the listener's goodwill; the note, "" when nobody minds."""
        if outcome.grade != NARROW:
            return ""
        return strain_attitude(self._state, self._npc_id(dialog, option["check"]))

    def _key(self, dialog: dict[str, Any], option: dict[str, Any]) -> list[str]:
        """The answer's identity: the same line to the same speaker, whenever it is offered."""
        text = f"{dialog.get('speaker') or dialog.get('prompt')}|{option['label']}"
        return [f"DIALOG:{hashlib.sha256(text.encode()).hexdigest()[:16]}"]

    def _situation(self, dialog: dict[str, Any], check: dict[str, Any]) -> str:
        odds = self.odds(dialog, check)
        return situation(self._state, self._avatar, self._attributes, odds.level, odds.bonus)

    def _failed(self, dialog: dict[str, Any], option: dict[str, Any]) -> bool:
        check = option.get("check")
        if not check or check.get("retry"):
            return False
        key = self._key(dialog, option)
        scene = self._state.current_scene_id
        return has_failed(self._state, scene, check["stat"], key, self._situation(dialog, check))

    def locked(self, dialog: dict[str, Any]) -> set[int]:
        """Indices of the answers that cannot be tried again yet."""
        options = dialog.get("options") or []
        failed = {o["index"] for o in options if self._failed(dialog, o)}
        return failed if len(failed) < len(options) else set()

    def roll(self, dialog: dict[str, Any], option: dict[str, Any]) -> CheckOutcome:
        check = option["check"]
        fingerprint = self._situation(dialog, check)
        outcome = CheckOutcome(
            self.odds(dialog, check), roll_die(self._state), check.get("reason") or option["label"]
        )
        if not outcome.success:
            scene = self._state.current_scene_id
            key = self._key(dialog, option)
            remember_failure(self._state, scene, check["stat"], key, fingerprint)
        return outcome

    def for_client(self, dialog: dict[str, Any]) -> dict[str, Any] | None:
        """The dialog as the client shows it, with the odds of every risky answer."""
        view = client_dialog(dialog)
        if view is None:
            return None
        locked = self.locked(dialog)
        for shown, option in zip(view["options"], dialog["options"], strict=True):
            if option.get("check"):
                shown["check"] = self.odds(dialog, option["check"]).as_dict()
                shown["locked"] = option["index"] in locked
        return view


def answerable_dialog(manager: Any, dialog: dict[str, Any]) -> dict[str, Any]:
    """The dialog for the Play-Agent: no locked answers, risky ones with their ``chance``."""
    if not any(option.get("check") for option in dialog["options"]):
        return dialog
    checks = DialogChecks(manager.adventure, manager.state, manager.avatar)
    locked = checks.locked(dialog)
    options = [
        {**o, "chance": checks.odds(dialog, o["check"]).chance} if o.get("check") else o
        for o in dialog["options"]
        if o["index"] not in locked
    ]
    return {**dialog, "options": options}


def open_dialog_view(adventure: Any, state: Any, avatar: Any) -> dict[str, Any] | None:
    """The dialog awaiting the player's answer as sent to the client."""
    dialog = pending_dialog(state.entity_states)
    if dialog is None:
        return None
    if not any(option.get("check") for option in dialog["options"]):
        return client_dialog(dialog)
    return DialogChecks(adventure, state, avatar).for_client(dialog)
