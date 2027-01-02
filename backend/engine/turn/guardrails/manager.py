"""Facade combining every Pass 1.5 guardrail."""

from __future__ import annotations

from typing import TYPE_CHECKING

from backend.engine.turn.guardrails.action_guards import ActionGuardMixin
from backend.engine.turn.guardrails.base import GuardrailBase
from backend.engine.turn.guardrails.containers import ContainerGuardMixin
from backend.engine.turn.guardrails.crafting import CraftingGuardMixin
from backend.engine.turn.guardrails.exits import ExitGuardMixin
from backend.engine.turn.guardrails.handover_recovery import HandoverRecoveryMixin
from backend.engine.turn.guardrails.handovers import ItemHandoverGuardMixin
from backend.engine.turn.guardrails.inspect import InspectGuardMixin
from backend.engine.turn.guardrails.items import ItemIntegrityMixin
from backend.engine.turn.guardrails.locks import LockEngineMixin
from backend.engine.turn.guardrails.progress import ProgressGuardMixin
from backend.engine.turn.guardrails.reading import ReadingMixin
from backend.engine.turn.guardrails.removals import InventoryRemovalGuardMixin
from backend.engine.turn.guardrails.reveals import RevealGuardMixin
from backend.engine.turn.guardrails.soft_rules import SoftRuleGuardMixin
from backend.engine.turn.guardrails.stack_amounts import StackAmountGuardMixin
from backend.engine.turn.guardrails.world_rules import WorldRulesMixin

if TYPE_CHECKING:
    from backend.engine.turn.host import TurnHost


class TurnGuardrailsManager(
    ActionGuardMixin,
    InspectGuardMixin,
    ContainerGuardMixin,
    ExitGuardMixin,
    LockEngineMixin,
    ItemIntegrityMixin,
    ItemHandoverGuardMixin,
    HandoverRecoveryMixin,
    InventoryRemovalGuardMixin,
    CraftingGuardMixin,
    StackAmountGuardMixin,
    RevealGuardMixin,
    ProgressGuardMixin,
    SoftRuleGuardMixin,
    WorldRulesMixin,
    ReadingMixin,
    GuardrailBase,
):
    """Server-side visibility authority and Pass 1.5 rule validations & reversions."""

    def __init__(self, manager: TurnHost) -> None:
        self.manager = manager


TurnGuardrailEnforcer = TurnGuardrailsManager
