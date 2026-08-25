"""Deploy the Idea Garden Agent to a managed Amazon Bedrock AgentCore Runtime using the
Bedrock AgentCore starter toolkit (Route A).

What this does (all via the official starter toolkit):
  1. configure(): generates an ARM64 Dockerfile from idea_garden/runtime_entrypoint.py,
     wires the execution role + requirements, and (optionally) auto-creates an ECR repo.
  2. launch(): builds the image, pushes to ECR, and creates the AgentCore Runtime.
  3. Enables MMDSv2 (required since 2026-06-30) via the control-plane API, because the
     CFN/runtime create path does not set it.

Prereqs:
  - The core stack is deployed (scripts/deploy.ps1) so IdeaGarden-Seeds/-Blooms and the
    IdeaGarden-AgentRole exist. Pass --role-arn to reuse that role, or use
    --auto-create-role to let the toolkit make one.
  - Docker running locally (the toolkit builds the image). Bedrock model access enabled.

Usage:
  python -m scripts.deploy_agentcore --region us-west-2 \
      --role-arn arn:aws:iam::<acct>:role/IdeaGarden-AgentRole

  # or let the toolkit create the execution role:
  python -m scripts.deploy_agentcore --region us-west-2 --auto-create-role
"""
from __future__ import annotations

import argparse
import sys

# Entry point the toolkit containerizes. Path is relative to repo root (the toolkit
# builds its Docker context from here).
ENTRYPOINT = "idea_garden/runtime_entrypoint.py"
AGENT_NAME = "IdeaGardenAgentRuntime"  # [a-zA-Z][a-zA-Z0-9_]{0,47}, no hyphens.


def main() -> int:
    parser = argparse.ArgumentParser(description="Deploy Idea Garden to AgentCore Runtime.")
    parser.add_argument("--region", default="us-west-2")
    parser.add_argument("--role-arn", default="", help="Execution role ARN (e.g. IdeaGarden-AgentRole).")
    parser.add_argument("--auto-create-role", action="store_true",
                        help="Let the toolkit create the execution role instead of --role-arn.")
    parser.add_argument("--seeds-table", default="IdeaGarden-Seeds")
    parser.add_argument("--blooms-table", default="IdeaGarden-Blooms")
    parser.add_argument("--no-mmdsv2", action="store_true",
                        help="Skip enabling MMDSv2 (not recommended; invokes will fail).")
    args = parser.parse_args()

    if not args.role_arn and not args.auto_create_role:
        parser.error("Provide --role-arn or --auto-create-role.")

    try:
        from bedrock_agentcore_starter_toolkit import Runtime
    except ImportError:
        print("ERROR: bedrock-agentcore-starter-toolkit is not installed. "
              "Run: pip install -r requirements.txt", file=sys.stderr)
        return 1

    runtime = Runtime()

    print(f"==> Configuring AgentCore Runtime '{AGENT_NAME}' ({args.region})...")
    configure_kwargs = dict(
        entrypoint=ENTRYPOINT,
        agent_name=AGENT_NAME,
        requirements_file="requirements.txt",
        region=args.region,
        auto_create_ecr=True,
    )
    if args.auto_create_role:
        configure_kwargs["auto_create_execution_role"] = True
    else:
        configure_kwargs["execution_role"] = args.role_arn
    runtime.configure(**configure_kwargs)

    print("==> Launching (build image -> push to ECR -> create runtime)...")
    # Inject the same runtime env the container needs to use DynamoDB.
    launch_result = runtime.launch(
        env_vars={
            "USE_DYNAMODB": "true",
            "AWS_REGION": args.region,
            "SEEDS_TABLE": args.seeds_table,
            "BLOOMS_TABLE": args.blooms_table,
        }
    )

    # The toolkit returns an object/dict with the runtime ARN + id (key names vary by
    # version); resolve defensively.
    agent_arn = (
        getattr(launch_result, "agent_arn", None)
        or (launch_result.get("agent_arn") if isinstance(launch_result, dict) else None)
    )
    agent_id = (
        getattr(launch_result, "agent_id", None)
        or (launch_result.get("agent_id") if isinstance(launch_result, dict) else None)
    )
    print(f"==> Runtime created. ARN: {agent_arn}")

    if not args.no_mmdsv2:
        _enable_mmdsv2(args.region, agent_id, agent_arn, args)

    print("\n==> Done. Set these to use the managed backend in the UI:")
    print(f"    AGENT_BACKEND=agentcore")
    print(f"    AGENTCORE_RUNTIME_ARN={agent_arn}")
    return 0


def _enable_mmdsv2(region, agent_id, agent_arn, args) -> None:
    """Enable MMDSv2 via the control-plane API (required for invocations since
    2026-06-30). update_agent_runtime requires the full artifact + role-arn, so we read
    the current config first and re-send it with metadata_configuration set."""
    import boto3

    ctl = boto3.client("bedrock-agentcore-control", region_name=region)
    runtime_id = agent_id or (agent_arn.split("/")[-1] if agent_arn else None)
    if not runtime_id:
        print("==> WARNING: could not resolve runtime id; skipped MMDSv2.", file=sys.stderr)
        return

    print("==> Enabling MMDSv2 on the runtime...")
    current = ctl.get_agent_runtime(agentRuntimeId=runtime_id)
    ctl.update_agent_runtime(
        agentRuntimeId=runtime_id,
        agentRuntimeArtifact=current["agentRuntimeArtifact"],
        roleArn=current["roleArn"],
        networkConfiguration=current.get("networkConfiguration", {"networkMode": "PUBLIC"}),
        protocolConfiguration=current.get("protocolConfiguration", {"serverProtocol": "HTTP"}),
        environmentVariables=current.get("environmentVariables", {}),
        metadataConfiguration={"requireMMDSV2": True},
    )
    print("==> MMDSv2 enabled.")


if __name__ == "__main__":
    raise SystemExit(main())
