# 🌱 Idea Garden — Deployment User Guide

This guide walks through deploying the Idea Garden Agent to AWS, from prerequisites to a
running app, and how to tear everything down. All infrastructure is one CloudFormation
stack, and the provisioning scripts are idempotent (safe to run repeatedly).

---

## 1. What gets deployed

The CloudFormation stack (`infra/idea-garden.yaml`) provisions:

| Resource | Purpose |
|----------|---------|
| DynamoDB table `IdeaGarden-Seeds` | Stores garden seeds (partition key `id`) |
| DynamoDB table `IdeaGarden-Blooms` | Stores proposed blooms (partition key `bloom_id`) |
| IAM role `IdeaGarden-AgentRole` | Least-privilege: `bedrock:InvokeModel*` + DynamoDB CRUD scoped to the two tables only |
| EC2 instance + security group *(optional)* | Runs the Streamlit container and exposes it on port 8501 |

Hosting (EC2) is **opt-in**. By default only the DynamoDB tables and IAM role are created,
so the data/agent core always deploys cleanly even if you run the UI locally.

---

## 2. Prerequisites

1. **AWS account** with permission to create DynamoDB tables, IAM roles, and (optionally) EC2.
2. **AWS credentials configured and valid** — run `aws configure` or export
   `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` / `AWS_SESSION_TOKEN`.
   Verify with:
   ```powershell
   aws sts get-caller-identity
   ```
   If this returns an `ExpiredToken` error, refresh your credentials before continuing.
3. **Amazon Bedrock model access** — enable access to the model in the Bedrock console
   (default: `global.anthropic.claude-sonnet-4-6`) in your target region.
   See: Bedrock console → *Model access*.
4. **AWS CLI v2** installed (`aws --version`).
5. **Python 3.10+** with the project virtual environment created:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
6. **PowerShell** (the provisioning scripts are `.ps1`). On non-Windows, run the
   equivalent `aws cloudformation deploy` commands shown in section 8.
7. *(Optional, only for hosted UI)* **Docker** and an **ECR** repository to hold the image.

---

## 3. Quick start (data + IAM core, run UI locally)

This is the fastest path and satisfies the "deployed on at least one AWS service"
requirement (DynamoDB + Bedrock).

```powershell
# From the repo root, with the venv active and valid AWS creds:
./scripts/deploy.ps1 -Region us-west-2
```

What this does, in order:
1. Checks the stack state (auto-deletes an unrecoverable `ROLLBACK_COMPLETE` stack first).
2. Creates or updates the CloudFormation stack (`aws cloudformation deploy`).
3. Loads the 5 canonical seeds into the `IdeaGarden-Seeds` table.
4. Prints the stack outputs (table names, role ARN).

Then run the UI locally against the real tables + Bedrock:

```powershell
$env:USE_DYNAMODB = "true"
$env:AWS_REGION   = "us-west-2"
streamlit run idea_garden/app.py
```

Open http://localhost:8501, paste an opportunity, and click **Analyze my Garden**.

---

## 4. Deploy with a hosted UI on EC2 (public URL)

Use this when you want a live URL (e.g. for the demo video).

### 4a. Build and push the container image to ECR

```powershell
$acct   = (aws sts get-caller-identity --query Account --output text)
$region = "us-west-2"
$repo   = "idea-garden"
$image  = "$acct.dkr.ecr.$region.amazonaws.com/$repo:latest"

# Create the ECR repo (ignore error if it already exists)
aws ecr create-repository --repository-name $repo --region $region

# Authenticate Docker to ECR
aws ecr get-login-password --region $region | docker login --username AWS --password-stdin "$acct.dkr.ecr.$region.amazonaws.com"

# Build and push
docker build -t $image .
docker push $image
```

### 4b. Deploy the stack with hosting enabled

```powershell
./scripts/deploy.ps1 -Region us-west-2 -DeployHosting $true -ContainerImage $image
```

The stack output **`AppUrl`** gives the Streamlit URL
(`http://<ec2-public-dns>:8501`). Allow ~2 minutes for the instance to install Docker
and start the container.

> **Security note:** the security group defaults to allowing port 8501 from `0.0.0.0/0`
> for demo convenience. For anything beyond a short-lived demo, restrict it by passing a
> narrower CIDR via the `AllowedIngressCidr` template parameter.

---

## 5. Tearing down

Delete everything the stack created:

```powershell
./scripts/teardown.ps1 -Region us-west-2
```

This is idempotent — if the stack doesn't exist, it exits cleanly with no error.

---

## 6. Delete and re-provision in one command

Useful before a clean demo run:

```powershell
./scripts/recreate.ps1 -Region us-west-2
# or with hosting:
./scripts/recreate.ps1 -Region us-west-2 -DeployHosting $true -ContainerImage $image
```

`recreate.ps1` runs `teardown.ps1` then `deploy.ps1` with the same parameters.

---

## 7. Script parameters

All three scripts share these parameters (defaults shown):

| Parameter | Default | Applies to | Notes |
|-----------|---------|-----------|-------|
| `-StackName` | `idea-garden` | all | CloudFormation stack name |
| `-Region` | `us-west-2` | all | AWS region |
| `-ProjectName` | `IdeaGarden` | deploy, recreate | Prefix for resource names / table names |
| `-DeployHosting` | `$false` | deploy, recreate | `$true` provisions the EC2 host |
| `-ContainerImage` | `""` | deploy, recreate | ECR image URI; required when `-DeployHosting $true` |
| `-SkipSeed` | (off) | deploy | Skip loading seeds into DynamoDB |

---

## 8. Manual / non-PowerShell deploy

If you can't run PowerShell, the scripts are thin wrappers around these commands:

```bash
# Deploy (create-or-update)
aws cloudformation deploy \
  --stack-name idea-garden \
  --template-file infra/idea-garden.yaml \
  --region us-west-2 \
  --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides ProjectName=IdeaGarden DeployHosting=false

# Load seeds
python -m idea_garden.load_seeds --table IdeaGarden-Seeds --region us-west-2

# View outputs
aws cloudformation describe-stacks --stack-name idea-garden \
  --region us-west-2 --query "Stacks[0].Outputs" --output table

# Tear down
aws cloudformation delete-stack --stack-name idea-garden --region us-west-2
aws cloudformation wait stack-delete-complete --stack-name idea-garden --region us-west-2
```

---

## 9. Configuration reference (environment variables)

The app and tools read these at runtime:

| Var | Default | Purpose |
|-----|---------|---------|
| `USE_DYNAMODB` | `false` | `true` to use DynamoDB; `false` uses local JSON |
| `AWS_REGION` | `us-west-2` | AWS region for Bedrock + DynamoDB |
| `BEDROCK_MODEL_ID` | `global.anthropic.claude-sonnet-4-6` | Bedrock model |
| `SEEDS_TABLE` / `BLOOMS_TABLE` | `IdeaGarden-Seeds` / `IdeaGarden-Blooms` | Table names |
| `AGENT_BACKEND` | `local` | `local` (in-process Strands) or `agentcore` |
| `AGENTCORE_HARNESS_ID` | *(empty)* | Harness ARN, required only when `AGENT_BACKEND=agentcore` |

---

## 10. Optional: managed operation with Bedrock AgentCore

To run the agent under a managed AgentCore Harness instead of in-process:

1. Deploy the Strands agent (`idea_garden/agent.py` + tools) to AgentCore using the
   AgentCore starter toolkit CLI, or declare an `AWS::BedrockAgentCore::Harness` resource.
2. Set the environment variables:
   ```powershell
   $env:AGENT_BACKEND        = "agentcore"
   $env:AGENTCORE_HARNESS_ID = "arn:aws:bedrock-agentcore:us-west-2:<acct>:harness/<name>-<id>"
   ```
3. The UI invokes the managed harness via `bedrock-agentcore:InvokeHarness`. If the
   managed call fails, it automatically falls back to the in-process agent.

---

## 11. Troubleshooting

| Symptom | Cause / Fix |
|---------|-------------|
| `ExpiredToken` on any AWS command | Refresh credentials (`aws configure` / new session token). |
| `AccessDeniedException` invoking the model | Enable Bedrock **Model access** for the model in your region. |
| Stack stuck in `ROLLBACK_COMPLETE` | `deploy.ps1` auto-deletes it before redeploying; or run `teardown.ps1` then `deploy.ps1`. |
| `AppUrl` not reachable | Wait ~2 min for EC2 user-data to install Docker and start the container; check the port 8501 security-group rule. |
| Emojis look garbled in the CLI | Handled in code (UTF-8 stdout); ensure you're on the provided scripts. |
| `-DeployHosting $true` fails validation | You must also pass `-ContainerImage <ecr-uri>`. |

---

## 12. Cost note

DynamoDB tables use **on-demand (PAY_PER_REQUEST)** billing, so idle cost is negligible.
The optional EC2 instance (`t3.small` by default) bills while running — **tear it down**
after your demo with `./scripts/teardown.ps1`. For current pricing, use the AWS Pricing
Calculator.
