"""CLI simulator for Talewyrd starter deck balance checks.

Usage:
    poetry run python scripts/simulate_talewyrd.py --variant quick --games 12
"""

from __future__ import annotations

import argparse

from backend.engine.cards.models import AiSkill, RulesVariant
from backend.engine.cards.simulator import run_round_robin


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate Talewyrd AI-vs-AI round robin.")
    parser.add_argument(
        "--variant",
        choices=[v.value for v in RulesVariant],
        default=RulesVariant.QUICK.value,
    )
    parser.add_argument("--games", type=int, default=8, help="Games per ordered deck pair.")
    parser.add_argument(
        "--skill",
        choices=[s.value for s in AiSkill],
        default=AiSkill.ADEPT.value,
    )
    args = parser.parse_args()

    results = run_round_robin(
        games_per_pair=args.games,
        variant=RulesVariant(args.variant),
        skill=AiSkill(args.skill),
    )
    print(f"Talewyrd {args.variant} simulation ({args.games} games/pair, skill={args.skill}):")
    print(f"{'Deck':<30} {'W':>4} {'L':>4} {'D':>4} {'Win%':>7} {'AvgR':>6}")
    for row in results:
        print(
            f"{row.deck_name:<30} {row.wins:>4} {row.losses:>4} {row.draws:>4} "
            f"{row.win_rate * 100:>6.1f}% {row.avg_rounds:>6.2f}"
        )


if __name__ == "__main__":
    main()
