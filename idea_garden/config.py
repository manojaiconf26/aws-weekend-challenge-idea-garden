"""Central configuration, driven by environment variables.

All settings have sensible defaults so the project runs locally with no setup.
Set USE_DYNAMODB=true (and AWS creds/region) to use real DynamoDB.
"""
import os

# AWS / Bedrock
AWS_REGION = os.environ.get("AWS_REGION", os.environ.get("AWS_DEFAULT_REGION", "us-west-2"))
# Amazon Nova Lite (lowest-cost multimodal tier; supports Converse API + tool use).
# Uses the US cross-region inference profile ("us.") which is required in us-west-2.
BEDROCK_MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "us.amazon.nova-lite-v1:0")

# Storage backend selection
# When false (default), tools use a local JSON file so the whole loop runs offline.
USE_DYNAMODB = os.environ.get("USE_DYNAMODB", "false").lower() in ("1", "true", "yes")

# DynamoDB table names (overridable via CloudFormation outputs / env)
SEEDS_TABLE = os.environ.get("SEEDS_TABLE", "IdeaGarden-Seeds")
BLOOMS_TABLE = os.environ.get("BLOOMS_TABLE", "IdeaGarden-Blooms")

# Local storage paths (fallback backend)
_HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(_HERE, "data")
SEEDS_SEED_FILE = os.path.join(DATA_DIR, "seeds.json")
# Mutable working copies live under a runtime dir so the canonical seed file stays pristine.
RUNTIME_DIR = os.environ.get("IDEA_GARDEN_RUNTIME_DIR", os.path.join(_HERE, ".runtime"))
LOCAL_SEEDS_FILE = os.path.join(RUNTIME_DIR, "seeds.json")
LOCAL_BLOOMS_FILE = os.path.join(RUNTIME_DIR, "blooms.json")

# Agent invocation backend: "local" (in-process Strands) or "agentcore" (managed).
AGENT_BACKEND = os.environ.get("AGENT_BACKEND", "local").lower()
# ARN of the managed AgentCore Runtime (from the CFN output AgentRuntimeArn or the
# starter toolkit launch result). AGENTCORE_HARNESS_ID is kept as a deprecated alias.
AGENTCORE_RUNTIME_ARN = os.environ.get(
    "AGENTCORE_RUNTIME_ARN", os.environ.get("AGENTCORE_HARNESS_ID", "")
)
# Deprecated alias retained for backward compatibility.
AGENTCORE_HARNESS_ID = AGENTCORE_RUNTIME_ARN
