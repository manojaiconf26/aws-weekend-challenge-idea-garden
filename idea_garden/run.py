"""CLI entrypoint: run the Idea Garden Agent over an opportunity.

Usage:
    python -m idea_garden.run                      # uses the canonical demo opportunity
    python -m idea_garden.run --reset              # reset seeds to canonical state first
    python -m idea_garden.run --opportunity "..."  # custom opportunity text
    python -m idea_garden.run --file path/to.txt   # opportunity from a file

Runs fully offline against local JSON by default. Set USE_DYNAMODB=true to use DynamoDB.
Requires AWS credentials with Bedrock access to invoke the model.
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
from .agent import analyze_opportunity, build_agent
from .storage import get_store

_DEMO_FILE = os.path.join(config.DATA_DIR, "demo_opportunity.txt")


def _load_demo_opportunity() -> str:
    with open(_DEMO_FILE, "r", encoding="utf-8") as fh:
        return fh.read()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Idea Garden Agent.")
    parser.add_argument("--opportunity", help="Opportunity text to analyze.")
    parser.add_argument("--file", help="Path to a file containing the opportunity text.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Reset seeds to the canonical state before running (local backend only).",
    )
    args = parser.parse_args()

    if args.reset and not config.USE_DYNAMODB:
        store = get_store()
        if hasattr(store, "reset_seeds"):
            store.reset_seeds()
            print("🔄 Seeds reset to canonical state.\n")

    if args.opportunity:
        opportunity = args.opportunity
    elif args.file:
        with open(args.file, "r", encoding="utf-8") as fh:
            opportunity = fh.read()
    else:
        opportunity = _load_demo_opportunity()

    print("=" * 70)
    print("🌱 IDEA GARDEN AGENT")
    print(f"   backend: {'DynamoDB' if config.USE_DYNAMODB else 'local JSON'} | "
          f"model: {config.BEDROCK_MODEL_ID}")
    print("=" * 70)

    agent = build_agent(callback_handler=None)
    result = analyze_opportunity(agent, opportunity)

    # Print the final structured answer reliably (independent of the stream callback).
    msg = result.message
    if isinstance(msg, dict):
        text = "".join(p.get("text", "") for p in msg.get("content", []) if isinstance(p, dict))
    else:
        text = str(msg)
    print("\n" + text)
    print("\n" + "=" * 70)


if __name__ == "__main__":
    main()
