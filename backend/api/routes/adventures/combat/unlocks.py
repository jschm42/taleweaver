"""Rule-based unlocking of the protagonist's special attacks."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm.attributes import flag_modified

from backend.engine.rules.action_unlocks import unlock_message, unlock_rule
from backend.engine.rules.hard_rule_evaluator import HardRuleEvaluator

# avatar.stats list -> (unlocked-id list, label used in the announcement)
_UNLOCKABLES = {
    "special_actions": ("unlocked_actions", "Special attack"),
    "talents": ("unlocked_talents", "Talent"),
}


class CombatUnlockMixin:
    """Evaluates unlock rules after every turn and announces new special attacks."""

    async def _rule_met(self, rule: dict[str, Any]) -> bool:
        script_context = None
        if str(rule.get("guard_expression") or "").strip():
            script_context = await self.manager._build_script_context()
        met, _reason = HardRuleEvaluator.evaluate_hard_rules(
            rule, self.avatar, self.state, script_context=script_context
        )
        return met

    async def _newly_unlocked(self, actions: list[Any], unlocked: set[str]) -> list[dict[str, Any]]:
        found = []
        for action in actions:
            if not isinstance(action, dict) or not action.get("is_locked"):
                continue
            if action.get("id") in unlocked:
                continue
            rule = unlock_rule(action)
            if HardRuleEvaluator.has_hard_rules(rule) and await self._rule_met(rule):
                found.append(action)
        return found

    async def _unlock_entries(self, list_key: str) -> list[str]:
        unlocked_key, label = _UNLOCKABLES[list_key]
        stats = dict(self.avatar.stats or {})
        unlocked = list(stats.get(unlocked_key) or [])
        newly = await self._newly_unlocked(list(stats.get(list_key) or []), set(unlocked))
        if not newly:
            return []

        stats[unlocked_key] = unlocked + [a["id"] for a in newly]
        self.avatar.stats = stats
        flag_modified(self.avatar, "stats")
        messages = [unlock_message(action, label) for action in newly]
        for msg in messages:
            await self._save_chat_message("system", msg)
        return messages

    async def check_special_unlocks(self) -> list[str]:
        """Unlocks special attacks and talents whose rules are now met. Returns the announcements."""
        messages = await self._unlock_entries("special_actions")
        return messages + await self._unlock_entries("talents")
