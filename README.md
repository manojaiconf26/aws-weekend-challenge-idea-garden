# 🌱 Idea Garden Agent

> Don't generate more ideas. Grow the ideas you already have until the right opportunity finds them.

An autonomous **Strands** agent on **Amazon Bedrock** that remembers dormant ideas, notices when a new opportunity makes an old one relevant, cross-pollinates them into a **🌸 Bloom**, and asks a human to decide. A thin **Streamlit** UI is a window into the agent; **DynamoDB** persists seeds and blooms; **CloudFormation** provisions everything with one command.

## Architecture

```
   User ── Streamlit UI (container: local / EC2 / Fargate)
                │
                ▼
      Idea Garden Agent (Strands, Python)   ← the star
           │              │
           ▼              ▼
      Bedrock model   4 Tools ──► DynamoDB (Seeds, Blooms)
                │
     (optional) AgentCore Runtime for managed operation
```

**Agent capabilities:** Remember · Discover · Connect · Reactivate · Bloom (+ human-in-the-loop).
**Four tools:** `search_garden`, `get_seed_details`, `record_bloom`, `update_seed_lifecycle`.

## Project layout

```
idea_garden/
  agent.py        # Strands agent: system prompt (5 capabilities) + build_agent()
  tools.py        # the 4 @tool functions
  storage.py      # LocalStore + DynamoStore behind get_store()
  invoke.py       # streaming dispatch (local Strands now; AgentCore-ready)
  agentcore_client.py     # managed backend: invoke_agent_runtime (data plane)
  runtime_entrypoint.py   # AgentCore Runtime entrypoint (BedrockAgentCoreApp)
  app.py          # Streamlit UI
  run.py          # CLI runner for the full loop
  load_seeds.py   # load canonical seeds into DynamoDB (idempotent)
  data/seeds.json # 5 seeds; "Edge Multimodal AI" starts DORMANT
infra/idea-garden.yaml   # CloudFormation: DynamoDB + IAM (+ optional EC2 host, + optional AgentCore Runtime)
scripts/                 # deploy.ps1/.bat, teardown, recreate, deploy_agentcore.py
tests/                   # pytest unit + end-to-end loop tests
```

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Needs AWS credentials with Amazon Bedrock access to invoke the model.
# Storage defaults to a local JSON file (no AWS needed for persistence).
streamlit run idea_garden/app.py          # UI
python -m idea_garden.run --reset         # CLI, canonical demo opportunity
python -m idea_garden.demo                # deterministic before/after walkthrough
python -m idea_garden.demo --dry-run      # offline-safe: shows garden state, no LLM call
pytest -q                                 # tests (no AWS needed)
```

## Provisioning automation (fully automatable)

All infrastructure is one CloudFormation stack. Scripts are idempotent and safe to re-run.

```powershell
# Create-or-update the stack + load seeds
./scripts/deploy.ps1 -Region us-west-2

# Delete everything
./scripts/teardown.ps1 -Region us-west-2

# Delete and re-provision in one command
./scripts/recreate.ps1 -Region us-west-2

# Optionally provision an EC2 host that runs the container:
./scripts/deploy.ps1 -DeployHosting $true -ContainerImage <ecr-image-uri>
```

The stack creates two DynamoDB tables (`IdeaGarden-Seeds`, `IdeaGarden-Blooms`) and a
least-privilege IAM role (Bedrock invoke + DynamoDB CRUD on exactly those two tables).
Hosting (EC2) is opt-in so the data/IAM core always deploys cleanly.

## Container

```powershell
docker build -t idea-garden .
docker run -p 8501:8501 -e USE_DYNAMODB=false idea-garden   # local demo
```

The same image runs on EC2 or Fargate; set `USE_DYNAMODB=true` and provide table names + an IAM role with the policy above.

## Configuration (env vars)

| Var | Default | Purpose |
|-----|---------|---------|
| `USE_DYNAMODB` | `false` | Use DynamoDB instead of local JSON |
| `AWS_REGION` | `us-west-2` | AWS region |
| `BEDROCK_MODEL_ID` | `us.amazon.nova-lite-v1:0` | Bedrock model (US cross-region inference profile) |
| `SEEDS_TABLE` / `BLOOMS_TABLE` | `IdeaGarden-Seeds` / `IdeaGarden-Blooms` | Table names |
| `AGENT_BACKEND` | `local` | `local` (in-process Strands) or `agentcore` (managed Runtime) |
| `AGENTCORE_RUNTIME_ARN` | _(empty)_ | ARN of the managed AgentCore Runtime (required when `AGENT_BACKEND=agentcore`) |

## Managed operation with Amazon Bedrock AgentCore (optional)

The agent runs in-process by default (`AGENT_BACKEND=local`). To run it on a managed
**AgentCore Runtime** (serverless, isolated microVM, observability), deploy the agent as
a container and point the UI at its ARN.

### Recommended: starter toolkit (`scripts/deploy_agentcore.py`)

`idea_garden/runtime_entrypoint.py` wraps the same Strands agent in `BedrockAgentCoreApp`
(the required `/invocations` + `/ping` HTTP contract). The
[Bedrock AgentCore starter toolkit](https://pypi.org/project/bedrock-agentcore-starter-toolkit/)
generates an **ARM64** Dockerfile, builds + pushes the image to ECR, and creates the
Runtime. Prereqs: the core stack deployed (for `IdeaGarden-AgentRole` + tables), Docker
running, and Bedrock model access.

```powershell
# 1. Deploy the core stack first (tables + IAM role)
./scripts/deploy.ps1 -Region us-west-2

# 2. Build + push + create the Runtime, reusing the stack's role, then enable MMDSv2
python -m scripts.deploy_agentcore --region us-west-2 `
    --role-arn arn:aws:iam::<acct>:role/IdeaGarden-AgentRole
# (or: --auto-create-role to let the toolkit make an execution role)

# 3. Point the UI at the managed Runtime (ARN is printed by step 2)
$env:AGENT_BACKEND        = "agentcore"
$env:AGENTCORE_RUNTIME_ARN = "arn:aws:bedrock-agentcore:us-west-2:<acct>:runtime/IdeaGardenAgentRuntime-<id>"
streamlit run idea_garden/app.py
```

The UI invokes the Runtime via `bedrock-agentcore:InvokeAgentRuntime`
(`idea_garden/agentcore_client.py`). If the managed call fails, it automatically falls
back to the in-process agent, so the demo never breaks.

**MMDSv2 note:** since 2026-06-30, AgentCore requires all runtimes to be MMDSv2-enabled or
invocations fail with a `ValidationException`. This is **not** settable via CloudFormation
(the `AWS::BedrockAgentCore::Runtime` resource has no metadata property), so both
`scripts/deploy_agentcore.py` and `scripts/deploy.ps1` enable it out-of-band via
`bedrock-agentcore-control update-agent-runtime` after the runtime is created.

### Alternative: declarative Runtime in CloudFormation

The stack can also create the Runtime directly (`AWS::BedrockAgentCore::Runtime`), for a
fully declarative "one command" deploy — but you must supply an ECR image you built
yourself (ARM64, `/invocations` + `/ping`):

```powershell
./scripts/deploy.ps1 -DeployAgentCoreRuntime $true `
    -AgentRuntimeImageUri <acct>.dkr.ecr.us-west-2.amazonaws.com/idea-garden-agent:latest
```

> **Pick one path, not both.** The starter toolkit and the CFN `DeployAgentCoreRuntime`
> path each create a Runtime. If you use the toolkit (recommended), leave
> `DeployAgentCoreRuntime=false` (the default) so you don't end up with two runtimes.

