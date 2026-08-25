"""AgentCore Runtime entrypoint for the Idea Garden Agent.

This module wraps the existing Strands agent (idea_garden.agent.build_agent) in the
AgentCore Runtime HTTP contract using BedrockAgentCoreApp. The starter toolkit
(scripts/deploy_agentcore.py) points its `entrypoint` at this file; AgentCore then
serves it on port 8080 with the required POST /invocations and GET /ping endpoints.

Invocation payload (JSON):
    {"prompt": "<opportunity text>"}   # preferred
    {"opportunity": "<opportunity text>"}  # also accepted

Response: the agent's final structured text (the 🌍/🌱/💤/🌸 report). Because the
Idea Garden agent runs a multi-step tool loop and returns one final structured answer,
we return it as a single JSON result rather than token streaming.

Storage: uses the same tools/storage as the local backend. Set USE_DYNAMODB=true plus
SEEDS_TABLE/BLOOMS_TABLE (injected as runtime env vars at deploy time) to persist to
DynamoDB.
"""
from __future__ import annotations

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from .agent import analyze_opportunity, build_agent

app = BedrockAgentCoreApp()

# One agent per container process; the tool loop is stateless across invocations.
_agent = build_agent(callback_handler=None)


def _extract_prompt(payload: dict) -> str:
    """Accept either {"prompt": ...} (AgentCore convention) or {"opportunity": ...}."""
    if not isinstance(payload, dict):
        return ""
    value = payload.get("prompt") or payload.get("opportunity") or ""
    return value.strip() if isinstance(value, str) else ""


def _result_text(result) -> str:
    """Flatten an AgentResult message into plain text."""
    msg = getattr(result, "message", result)
    if isinstance(msg, dict):
        parts = msg.get("content", [])
        return "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    return str(msg)


@app.entrypoint
def invoke(payload, context=None):
    """Handle an AgentCore Runtime invocation.

    Runs the full REMEMBER->DISCOVER->CONNECT->REACTIVATE->BLOOM loop for the given
    opportunity and returns the final structured report.
    """
    opportunity = _extract_prompt(payload)
    if not opportunity:
        return {"error": "Invalid input: provide a non-empty 'prompt' (opportunity text)."}

    result = analyze_opportunity(_agent, opportunity)
    return {"result": _result_text(result)}


if __name__ == "__main__":
    app.run()
