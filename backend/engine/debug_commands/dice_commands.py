"""``/debug dice N``: the next check shows this d20."""

from __future__ import annotations

from backend.engine.checks.state import force_next_die
from backend.engine.debug_commands.context import DebugContext

USAGE = "DEBUG ERROR: Usage: /debug dice N (1 to 20, sets the d20 of the next check)"


async def dice_command(ctx: DebugContext) -> str:
    parts = ctx.args.split()
    value = parts[1] if len(parts) == 2 else ""
    if not value.isdecimal() or not 1 <= int(value) <= 20:
        return USAGE
    force_next_die(ctx.state, int(value))
    return f"DEBUG: The next check rolls a {int(value)}."
