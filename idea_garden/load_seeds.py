"""Load the canonical seeds into the DynamoDB Seeds table.

Idempotent: uses put_item, so re-running restores seeds to their canonical state
(useful before a demo). Reads table name from SEEDS_TABLE env or --table.

Usage:
    python -m idea_garden.load_seeds --table IdeaGarden-Seeds --region us-west-2
    python -m idea_garden.load_seeds --profile dev-user
"""
from __future__ import annotations

import argparse
import json

from . import config


def main() -> None:
    parser = argparse.ArgumentParser(description="Load canonical seeds into DynamoDB.")
    parser.add_argument("--table", default=config.SEEDS_TABLE)
    parser.add_argument("--region", default=config.AWS_REGION)
    parser.add_argument("--profile", default=None, help="AWS named profile to use.")
    args = parser.parse_args()

    import boto3

    with open(config.SEEDS_SEED_FILE, "r", encoding="utf-8") as fh:
        seeds = json.load(fh)

    session = boto3.Session(profile_name=args.profile) if args.profile else boto3.Session()
    table = session.resource("dynamodb", region_name=args.region).Table(args.table)
    with table.batch_writer() as batch:
        for seed in seeds:
            batch.put_item(Item=seed)

    print(f"Loaded {len(seeds)} seeds into '{args.table}' ({args.region}).")


if __name__ == "__main__":
    main()
