"""Exit guard: locked exits need their requirements, closed ones their opening hours."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import and_, or_, select

from backend.engine.interaction.exit_access_flow import load_exit_gate
from backend.engine.rules.rule_engine import ExitUpdate, GameEvent
from backend.engine.turn.guardrails.locks import LockSpec
from backend.engine.world.exit_labels import capitalized, exit_phrase
from backend.models.world_entity import WorldExit

_CODE_FAILURE = "{name} answers with a cold red blink. That code won't open the way."


@dataclass
class SceneExit:
    """An exit as seen from the current scene (bidirectional exits may be stored reversed)."""

    row: WorldExit
    from_scene_id: str
    to_scene_id: str

    def matches(self, update: ExitUpdate) -> bool:
        return update.from_scene_id == self.from_scene_id and update.to_scene_id == self.to_scene_id


class ExitGuardMixin:
    """Validates GM unlocks and traversals of locked exits."""

    async def _scene_exits(self) -> list[SceneExit]:
        current = self.state.current_scene_id
        res = await self.db.execute(
            select(WorldExit).where(
                WorldExit.session_id == self.game_id,
                or_(
                    WorldExit.from_scene_id == current,
                    and_(WorldExit.to_scene_id == current, WorldExit.exit_type == "bidirectional"),
                ),
            )
        )
        exits = []
        for row in res.scalars().all():
            forward = row.from_scene_id == current
            exits.append(
                SceneExit(
                    row=row,
                    from_scene_id=row.from_scene_id if forward else row.to_scene_id,
                    to_scene_id=row.to_scene_id if forward else row.from_scene_id,
                )
            )
        return exits

    @staticmethod
    def _exit_spec(scene_exit: SceneExit, being_unlocked: bool) -> LockSpec:
        row = scene_exit.row
        # Unlabelled exits are named after the scene they lead to from here.
        name = capitalized(exit_phrase(row.label, target_scene_id=scene_exit.to_scene_id))
        return LockSpec(
            script_target_id=str(row.id),
            name=name,
            code=str(row.code_to_unlock or "").strip(),
            item_id=str(row.item_to_unlock or "").strip().upper(),
            rule=str(row.rule_to_unlock or "").strip(),
            expression=str(row.unlock_expression or "").strip(),
            failure_script=str(row.on_unlock_failure_script or ""),
            failure_text=str(row.on_unlock_failure_text or ""),
            being_unlocked=being_unlocked,
            explicit_unlock_required=False,
            rule_uses_switch_flags=False,
            code_failure_text=_CODE_FAILURE.format(name=name),
            rule_failure_text=f"{name} is locked.",
        )

    @staticmethod
    def _set_exit_lock(event: GameEvent, scene_exit: SceneExit, locked: bool) -> None:
        updates = [up for up in event.updated_exits or [] if not scene_exit.matches(up)]
        updates.append(
            ExitUpdate(
                from_scene_id=scene_exit.from_scene_id,
                to_scene_id=scene_exit.to_scene_id,
                is_locked=locked,
            )
        )
        event.updated_exits = updates

    def _block_exit(self, event: GameEvent, scene_exit: SceneExit) -> None:
        self._set_exit_lock(event, scene_exit, locked=True)
        if event.new_scene_id == scene_exit.to_scene_id:
            event.new_scene_id = None
            event.exit_label = None
            event.scene_label = None
        self._revoke_turn_rewards(event)

    async def _guard_exit(
        self, event: GameEvent, lowered: str, scene_exit: SceneExit
    ) -> str | None:
        if not scene_exit.row.is_locked:
            return None
        being_unlocked = any(
            scene_exit.matches(up) and not up.is_locked for up in event.updated_exits or []
        )
        if not being_unlocked and event.new_scene_id != scene_exit.to_scene_id:
            return None

        spec = self._exit_spec(scene_exit, being_unlocked)
        reason = await self._lock_failure(spec, lowered, set())
        if reason is None:
            # Requirements met: persist the unlock so the exit stays open.
            self._set_exit_lock(event, scene_exit, locked=False)
            return None
        self._block_exit(event, scene_exit)
        return await self._run_lock_failure_hooks(spec, reason)

    async def _closed_way(self, event: GameEvent, scene_exits: list[SceneExit]) -> list[str]:
        """Stops a move through an exit outside its opening hours (``rules/exit_access.py``).

        The move stands when another exit to the same scene is open.
        """
        ways = [way for way in scene_exits if way.to_scene_id == event.new_scene_id]
        if not ways:
            return []
        gate = await load_exit_gate(self.db, self.state, [way.row for way in ways], self.adventure)
        closures = [gate.closure(way.row, way.from_scene_id) for way in ways]
        if None in closures:
            return []
        event.new_scene_id = None
        event.exit_label = None
        event.scene_label = None
        self._revoke_turn_rewards(event)
        return [closures[0].text]

    async def _enforce_exit_unlock_guardrails(self, event: GameEvent, user_msg: str) -> list[str]:
        """Blocks traversal/unlock of locked exits whose code, key item, rule or guard is not satisfied."""
        lowered = (user_msg or "").strip().lower()
        if not lowered and not event.new_scene_id:
            return []
        scene_exits = await self._scene_exits()
        reasons = await self._closed_way(event, scene_exits)
        if not lowered:
            return reasons
        for scene_exit in scene_exits:
            reason = await self._guard_exit(event, lowered, scene_exit)
            if reason is not None:
                reasons.append(reason)
        return reasons
