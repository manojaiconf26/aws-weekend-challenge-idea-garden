# Weekend Creative Agent Challenge: Idea Garden

**Tag:** #agents

> Don't generate more ideas. Grow the ideas you already have until the right opportunity finds them.

## The vision — and what it does

Every builder has a graveyard of half-explored ideas: a robotics side project, a security experiment, a notebook of "someday" concepts. Ideas are everywhere, but *opportunities* are temporary — and the two rarely line up in time. Months later a new challenge appears that would have been the perfect home for something you already explored, but you have long since forgotten it.

**Idea Garden** is an autonomous agent that fixes this. It is not another idea *generator*. Its job is to **preserve human creativity and recognize when an old idea suddenly becomes relevant again** because the world changed.

The agent keeps a "garden" of seeds (your past ideas and projects, each with capabilities and a lifecycle state). When you feed it a new opportunity — a hackathon brief, a problem statement, a new technology — it autonomously runs a five-step loop: **Remember** the garden, **Discover** the opportunity, **Connect** ideas by *relationship* rather than keyword similarity, **Reactivate** any dormant seed that now matters, and propose a **🌸 Bloom**: a cross-pollinated concept that explains what connects, what can be reused, and what is new. Crucially, the human stays in control — the agent discovers possibilities; you decide what to grow (Accept / Explore / Keep Dormant / Reject).

The signature moment: a seed sitting quietly as 💤 *DORMANT* lights up as 🌿 *REACTIVATED* the instant an opportunity makes it useful again.

## How I built it

I made one deliberate architectural bet: **the agent is the product; everything else is a thin window over it.** A weekend is short, so I built the intelligence first and kept the UI and infrastructure minimal.

The agent is a single **Strands Agents** agent with a focused system prompt encoding the five capabilities and a strict structured-output format. It has exactly four tools — `search_garden`, `get_seed_details`, `record_bloom`, and `update_seed_lifecycle` — each a plain Python function exposed with Strands' `@tool` decorator. The agent decides when to call them; the autonomous loop (search → inspect → reactivate → bloom → record) emerges from the model reasoning over the tools, not from hard-coded orchestration.

Key decisions and challenges:

- **Core-first, showcase-second.** I built the agent to run in-process against local JSON so the whole loop worked offline before any cloud dependency existed. This guaranteed a submittable artifact at every step.
- **Storage behind one interface.** A `get_store()` factory swaps a local-file backend for DynamoDB via a single environment variable, so the same code runs on a laptop or in AWS.
- **Deterministic demo.** For a reliable "magic moment," I weighted the search scoring so an offline-autonomy opportunity reliably surfaces the dormant *Edge Multimodal AI* seed. A `--dry-run` mode makes the demo verifiable without a model call.
- **Full provisioning automation.** One CloudFormation template plus idempotent batch scripts (`deploy.bat`, `teardown.bat`, `recreate.bat`) mean the entire environment can be destroyed and rebuilt with a single command. A one-click `deploy_all.bat` provisions the core stack, builds and pushes the container, and stands up the managed AgentCore Runtime end-to-end.
- **A real bug I hit:** emoji output crashed on the default Windows console (cp1252). I fixed it in-code by reconfiguring stdout to UTF-8 rather than relying on an environment variable.

## AWS services used + architecture

```
   User ── Streamlit UI (container: local / EC2 / Fargate)
                │
                ▼
      Idea Garden Agent (Strands, Python)   ← the star
           │              │
           ▼              ▼
   Amazon Bedrock    4 Tools ──► Amazon DynamoDB (Seeds, Blooms)
                │
     (optional) Amazon Bedrock AgentCore Runtime for managed operation
```

- **Amazon Bedrock** — the foundation model powering the agent's reasoning.
- **Amazon DynamoDB** — two tables persist seeds and blooms.
- **AWS CloudFormation** — one stack provisions the tables, a least-privilege IAM role (Bedrock invoke + DynamoDB CRUD scoped to exactly those two tables), and an optional EC2 host that runs the container.
- **Amazon EC2 / Fargate** — hosting-agnostic container for the Streamlit UI.
- **Amazon Bedrock AgentCore Runtime** (optional) — a managed, serverless runtime (isolated microVM, observability) for operating the agent. The agent is packaged as a container implementing the runtime's `/invocations` + `/ping` contract, then invoked via `InvokeAgentRuntime`, with an in-process fallback so the demo never breaks.

## What I learned

Constraining the agent to four small tools and one strong prompt produced more reliable autonomy than a larger, more clever design would have. Keeping the storage layer behind one interface made "local demo" and "AWS deployment" the same code path, which removed a whole class of last-minute surprises. And treating the article and the deterministic demo as first-class deliverables — not afterthoughts — kept the build honest: if I couldn't demo the magic moment in two minutes, it wasn't done.

## Try it

Code and full run/deploy instructions are in the repository: **https://github.com/manojaiconf26/aws-weekend-challenge-idea-garden**.
