#!/usr/bin/env python3
"""Show the estimated token share of every Pass 1 / Pass 2 prompt block of a session.

The context is built with the real ``TurnLlmContextBuilder.build_context``; tokens are
estimated as ``ceil(chars / 4)`` per block (``backend.engine.turn.prompt_token_budget``).
Nothing is written: the database transaction is rolled back at the end.

Usage:
  python scripts/prompt_token_budget.py [--latest | --session-id <id>] [--adventure-id <id>]
                                        [--user-message "I look around."] [--language de]
                                        [--format text|json] [--db path/to/taleweaver.db]
                                        [--env-file path/to/.env]
  python scripts/prompt_token_budget.py --list-sessions [--adventure-id <id>]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

LIST_LIMIT = 20


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--session-id", help="Session (game) id to measure.")
    target.add_argument(
        "--latest", action="store_true", help="Measure the latest session (default)."
    )
    target.add_argument("--list-sessions", action="store_true", help="List recent sessions.")
    parser.add_argument("--adventure-id", help="Only consider sessions of this template id.")
    parser.add_argument("--user-message", default="I look around.", help="Player action.")
    parser.add_argument("--language", default=None, help="Bable Fish narration language.")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--db", help="Path to a SQLite database file.")
    parser.add_argument("--env-file", help="Extra .env file to load (keys, settings).")
    return parser.parse_args(argv)


def configure_environment(args: argparse.Namespace) -> None:
    """Sets the DB URL and env before the backend settings are imported."""
    if args.env_file:
        from dotenv import load_dotenv

        load_dotenv(args.env_file, override=False)
    if args.db:
        db_path = Path(args.db).expanduser().resolve()
        if not db_path.is_file():
            raise SystemExit(f"Database file not found: {db_path}")
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_path}"


async def list_sessions(db: Any, adventure_id: str | None, limit: int) -> list[Any]:
    from sqlalchemy import select

    from backend.models.game_session import GameSession

    query = select(GameSession)
    if adventure_id:
        query = query.where(GameSession.template_id == adventure_id)
    query = query.order_by(
        GameSession.last_played_at.desc().nulls_last(), GameSession.id.desc()
    ).limit(limit)
    return list((await db.execute(query)).scalars().all())


async def resolve_session(db: Any, args: argparse.Namespace) -> Any | None:
    from sqlalchemy import select

    from backend.models.game_session import GameSession

    if args.session_id:
        result = await db.execute(select(GameSession).where(GameSession.id == args.session_id))
        return result.scalars().first()
    sessions = await list_sessions(db, args.adventure_id, 1)
    return sessions[0] if sessions else None


def print_session_list(sessions: list[Any]) -> None:
    for session in sessions:
        played = session.last_played_at.isoformat() if session.last_played_at else "-"
        print(f"{session.id}  {session.status!s:<10}  {played:<32}  {session.adventure_title}")


async def build_report(db: Any, session: Any, args: argparse.Namespace) -> Any:
    """Loads the session like a turn does and measures its prompt blocks."""
    from sqlalchemy import select

    from backend.core.global_settings import apply_global_settings
    from backend.engine.audio.browser_tts import uses_vocal_tags
    from backend.engine.turn.prompt_token_budget import build_prompt_budget
    from backend.engine.turn.silent_protagonist import silent_protagonist_rule
    from backend.engine.turn.turn_llm_pipeline import TurnLlmContextBuilder
    from backend.engine.turn.turn_manager import GameTurnManager
    from backend.models.user import User

    user = (await db.execute(select(User).where(User.id == session.user_id))).scalars().first()
    if user is None:
        raise SystemExit(f"Owner of session {session.id} not found.")
    await apply_global_settings(db, user)
    manager = GameTurnManager(db, session.id, user)
    if not await manager.initialize():
        raise SystemExit(f"Session {session.id} could not be initialized.")
    ctx = await TurnLlmContextBuilder(manager).build_context(
        user_msg=args.user_message, language=args.language
    )
    adventure = manager.adventure
    tts_settings = user.tts_settings or {}
    return build_prompt_budget(
        ctx,
        adventure=adventure,
        state=manager.state,
        rule_enforcement_mode=adventure.rule_enforcement_mode,
        user_msg=args.user_message,
        quests=manager._build_mechanics_quests(),
        mechanics_awards=ctx.mechanics_awards,
        narration_style=getattr(manager.state, "narration_style", None),
        narrator_voice=getattr(adventure, "narrator_voice", None),
        tts_provider=tts_settings.get("provider", "google"),
        use_vocal_tags=uses_vocal_tags(tts_settings),
        is_chat_mode=not adventure.strict_rules and not adventure.is_adventure_generator,
        silent_protagonist_rule_text=silent_protagonist_rule(manager.state),
        avatar=manager.avatar,
        session_id=session.id,
        adventure_title=session.adventure_title,
    )


def render_text(data: dict[str, Any]) -> str:
    lines = [
        f"Session:   {data['session_id']}",
        f"Adventure: {data['adventure_title']} ({data['adventure_id']})",
        f"Mode:      {data['rule_enforcement_mode']}",
        f"Message:   {data['user_message']!r}",
        "",
    ]
    header = f"  {'key':<24} {'label':<40} {'role':<7} {'chars':>8} {'tokens':>7} {'share':>7}"
    for pass_name in ("pass1", "pass2"):
        lines.append(f"{pass_name.upper()}")
        lines.append(header)
        for block in (b for b in data["blocks"] if b["pass"] == pass_name):
            lines.append(
                f"  {block['key']:<24} {block['label'][:40]:<40} {block['role']:<7} "
                f"{block['chars']:>8} {block['tokens']:>7} {block['share_percent']:>6.1f}%"
            )
        lines.append(
            f"  {'TOTAL':<24} {'':<40} {'':<7} {data['pass_chars'][pass_name]:>8} "
            f"{data['pass_totals'][pass_name]:>7}"
        )
        lines.append("")
    lines.append(f"Overall total: {data['pass_totals']['total']} tokens")
    lines.append(data["method"])
    lines.extend(f"Note: {note}" for note in data["notes"])
    return "\n".join(lines)


async def run(args: argparse.Namespace) -> int:
    from sqlalchemy.exc import OperationalError

    from backend.core.database import AsyncSessionLocal, engine

    try:
        async with AsyncSessionLocal() as db:
            return await _run_in_session(db, args)
    except OperationalError as error:
        print(f"Database is not usable (no TaleWeaver schema?): {error.orig}", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()


async def _run_in_session(db: Any, args: argparse.Namespace) -> int:
    # Read-only: keep any write of the loaders inside the transaction, then roll back.
    db.commit = db.flush
    try:
        if args.list_sessions:
            sessions = await list_sessions(db, args.adventure_id, LIST_LIMIT)
            if not sessions:
                print("No sessions found.", file=sys.stderr)
                return 1
            print_session_list(sessions)
            return 0
        session = await resolve_session(db, args)
        if session is None:
            print("No matching session found.", file=sys.stderr)
            return 1
        data = (await build_report(db, session, args)).to_dict()
        print(json.dumps(data, indent=2) if args.format == "json" else render_text(data))
        return 0
    finally:
        await db.rollback()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_environment(args)
    return asyncio.run(run(args))


if __name__ == "__main__":
    sys.exit(main())
