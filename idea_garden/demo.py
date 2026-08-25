"""Deterministic demo for the Idea Garden Agent.

Produces the repeatable "magic moment": a garden with a DORMANT seed, a scripted
offline-autonomy opportunity, the agent's autonomous reactivation of the dormant seed,
and a proposed Bloom.

Usage:
    python -m idea_garden.demo            # full run (needs Bedrock creds)
    python -m idea_garden.demo --dry-run  # no LLM call; prints garden state only

Runs on the local backend by default so it's fully repeatable and offline-friendly.
"""
from __future__ import annotations

import argparse
import os
import sys

# Ensure emoji/UTF-8 output works on Windows consoles (cp1252 by default).
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

from . import config
from .storage import get_store

LIFECYCLE_EMOJI = {
    "ACTIVE": "🌱",
    "DORMANT": "💤",
    "REACTIVATED": "🌿",
    "GROWING": "🌸",
    "ARCHIVED": "🥀",
}


def _print_garden(title: str) -> None:
    print(f"\n{title}")
    print("-" * len(title))
    for seed in sorted(get_store().list_seeds(), key=lambda s: s["title"]):
        emoji = LIFECYCLE_EMOJI.get(seed.get("lifecycle_state"), "🌱")
        print(f"  {emoji} {seed['title']:<22} [{seed.get('lifecycle_state')}]")


def _print_blooms() -> None:
    blooms = get_store().list_blooms()
    if not blooms:
        print("\n(no blooms recorded)")
        return
    print("\n🌸 Recorded Blooms")
    print("-" * 17)
    for b in blooms:
        print(f"  • {b['proposed_concept']}  (combines: {', '.join(b.get('seed_ids', []))})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Idea Garden deterministic demo.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Skip the LLM call; just reset and print the garden (offline-safe).",
    )
    args = parser.parse_args()

    store = get_store()
    if hasattr(store, "reset_seeds"):
        store.reset_seeds()
        if hasattr(store, "_write"):
            store._write(config.LOCAL_BLOOMS_FILE, [])

    print("=" * 70)
    print("🌱 IDEA GARDEN — DETERMINISTIC DEMO")
    print("=" * 70)

    _print_garden("STEP 1 — The Garden (before)")
    print("\n   Notice: 'Edge Multimodal AI' is 💤 DORMANT.")

    demo_file = os.path.join(config.DATA_DIR, "demo_opportunity.txt")
    with open(demo_file, "r", encoding="utf-8") as fh:
        opportunity = fh.read()

    print("\nSTEP 2 — A new opportunity arrives")
    print("-" * 34)
    print("   Build an autonomous AI system that operates without cloud connectivity.")

    if args.dry_run:
        print("\n[--dry-run] Skipping the agent invocation. "
              "Run without --dry-run (with Bedrock creds) to see the full loop.")
        return

    print("\nSTEP 3 — The Idea Garden Agent reasons autonomously\n")
    from .agent import analyze_opportunity, build_agent

    agent = build_agent(callback_handler=None)
    result = analyze_opportunity(agent, opportunity)
    msg = result.message
    if isinstance(msg, dict):
        text = "".join(p.get("text", "") for p in msg.get("content", []) if isinstance(p, dict))
    else:
        text = str(msg)
    print(text)

    _print_garden("\nSTEP 4 — The Garden (after)")
    _print_blooms()

    print("\n" + "=" * 70)
    print("Human decides what to grow: Accept / Explore / Keep Dormant / Reject")
    print("=" * 70)


if __name__ == "__main__":
    main()
