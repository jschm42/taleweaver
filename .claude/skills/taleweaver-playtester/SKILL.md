---
name: taleweaver-playtester
description: Playtest a TaleWeaver adventure as a player (or step the built-in Play-Agent) against a running TaleWeaver server via MCP tools, check game state for desyncs and blockers, and write a structured bug report. Use when the user asks to play, test, QA, or verify an adventure end-to-end on the TaleWeaver server or Docker container.
---

# TaleWeaver Playtester (MCP)

Use this skill to test an adventure like a real player through TaleWeaver's embedded MCP server and log every bug, blocker, or state mismatch you discover.

## Prerequisites

The target TaleWeaver server (e.g. Docker container) must have MCP enabled with:
- `read_sessions` (on by default) — provides `get_player_view`, `get_session_state`, `get_session_chat`, `check_session_integrity`, `get_session_checkpoints`
- `play_adventures` (off by default — must be enabled in Admin → MCP and allowed on the token or `mcp:write` scope) — provides `start_game_session`, `play_turn`, `answer_dialog_choice`, `run_play_agent_turn`
- `diagnostics` (optional) — provides `get_llm_telemetry` for latency/pipeline errors

Never guess or leak lock codes, hidden entities, or plot secrets from `get_session_state` while playing in **blind player mode**. Only use `get_session_state` / `check_session_integrity` to verify bugs after observing an issue or at the end of a chapter.

## Test Modes

1. **Direct player mode (default):** You play the adventure yourself using `start_game_session` → `get_player_view` → `play_turn` / `answer_dialog_choice`.
2. **Play-Agent supervision mode:** You step TaleWeaver's built-in Play-Agent via `run_play_agent_turn` (optionally passing `instruction`, `personality`, or `dialogue_level`) and verify each turn's narration, actions, and world diff.

## Workflow

1. **Start or resume a session.**
   - New run: call `start_game_session(adventure="<title or id>")` and note `session_id`.
   - Resume: call `list_sessions` and then `get_player_view(session_id="...")`.

2. **Observe before acting.**
   Read the initial `view`: `scene`, `exits` (note locked exits and hints), `entities`, `sheet` (inventory, stats, quests), `combat`, `pending_dialog`, and `terminal_flags`.

3. **Play turn by turn.**
   - If `pending_dialog` is set, answer it first with `answer_dialog_choice(session_id, dialog_id, index)`.
   - Use direct commands where a human would click a UI control:
     - `/go <exit or scene>` — move through an open exit
     - `/travel <visited scene>` — walk back along known open exits
     - `/unlock <target> with <item>` or `/unlock <target> code <code>`
     - `/open <container>`, `/take <item>`, `/put <item> in <container>`, `/give <item> to <npc>`, `/flip <switch>`
     - Free text or `/say <npc> <text>` for dialogue, investigation, combat, and creative actions
   - After every turn, inspect:
     - `narration` (what the GM told the player)
     - `system_messages` (engine feedback)
     - `error_events` (any SSE error emitted during the turn — always log!)
     - `changes` (actual world state diff: items, switches, locks, location)
     - `view` (current player-visible state)

4. **Check for bugs systematically.**
   Watch for these categories on every turn:
   - **`blocker`**: Cannot progress despite following valid clues, dead-end scene, unreachable goal, stuck turn (3+ turns without state change), or unsolvable puzzle.
   - **`state-desync`**: Narration claims something changed (item taken, door unlocked, NPC moved, damage dealt), but `changes` / `view` / `sheet` does not reflect it.
   - **`script-error`**: Non-empty `error_events`, failed dialog choice, broken switch/container trigger, or unexpected exception message.
   - **`integrity`**: Run `check_session_integrity(session_id)` at chapter transitions or after inventory/equipment bugs.
   - **`narrative`**: Contradictory facts, premature spoilers, wrong NPC name/location, or broken immersion.
   - **`ux`**: Confusing exit labels, missing hints for a locked obstacle, or unhelpful system error text.

5. **Confirm and record suspected bugs.**
   When you notice something wrong:
   - Call `check_session_integrity(session_id)` and (when diagnosing root cause) `get_session_state(session_id)` to verify the true DB state.
   - Optionally check `get_llm_telemetry(since_minutes=15)` if a turn timed out or felt abnormally slow.
   - Keep playing other paths when possible unless the bug completely blocks the session.

## Bug Report Format

Write a concise Markdown report (in your scratchpad or where the user asks) with:

```markdown
# Playtest Report: <Adventure Title>

- **Session ID:** `<session_id>`
- **Mode:** direct player / Play-Agent supervision
- **Outcome:** completed / game over / blocked / stopped after N turns

## Summary
- Turns played: N
- Errors found: N (blocker: X, state-desync: Y, script-error: Z, narrative: W, ux: V)

## Findings

### [SEVERITY] [CATEGORY] Short title
- **Turn / Scene:** Turn N — `<scene_label>` (`<scene_id>`)
- **Action:** `<exact command or text sent>`
- **Expected:** What should have happened
- **Observed:** Narration / system message / `error_events` / `changes`
- **State check:** Relevant output from `view`, `get_session_state`, or `check_session_integrity`
- **Repro steps:** Minimal sequence from start or checkpoint
```

If no bugs were found, report the turns played, scenes visited, puzzles solved, and confirm `error_events` stayed empty and `check_session_integrity` passed.
