"""Agent invocation abstraction.

Provides a single `stream_analysis(opportunity)` generator that yields text/tool
events, regardless of whether the agent runs in-process (Strands) or via a managed
AgentCore endpoint. The Streamlit UI depends only on this module.

Backend is selected by config.AGENT_BACKEND:
- "local"     -> in-process Strands agent (default; always works with Bedrock creds).
- "agentcore" -> managed AgentCore harness/runtime via boto3 (Task 6, optional).
"""
from __future__ import annotations

import asyncio
from typing import Iterator

from . import config
from .agent import analyze_opportunity, build_agent

# One agent instance per process (Streamlit reruns the script, so cache at module level).
_agent = None


def _get_agent():
    global _agent
    if _agent is None:
        _agent = build_agent(callback_handler=None)  # UI renders the stream itself
    return _agent


def _analysis_prompt(opportunity: str) -> str:
    return (
        "A new opportunity has appeared. Analyze my Idea Garden and identify anything "
        "that may be relevant, reactivate dormant ideas that now matter, and propose a "
        "Potential Bloom.\n\nOPPORTUNITY:\n"
        f"{opportunity}"
    )


def stream_analysis_local(opportunity: str) -> Iterator[dict]:
    """Yield streaming events from the in-process Strands agent.

    Each event is a dict with either:
      {"type": "text", "data": "..."}          incremental model text
      {"type": "tool", "name": "search_garden"} a tool invocation started
    """
    agent = _get_agent()

    async def _run():
        events = []
        async for ev in agent.stream_async(_analysis_prompt(opportunity)):
            if "data" in ev:
                events.append({"type": "text", "data": ev["data"]})
            elif "current_tool_use" in ev and ev["current_tool_use"].get("name"):
                events.append({"type": "tool", "name": ev["current_tool_use"]["name"]})
        return events

    # Streamlit runs sync; collect events then replay. (Simplicity over true streaming.)
    for ev in asyncio.run(_run()):
        yield ev


def analyze_blocking(opportunity: str) -> str:
    """Run the agent and return the final text (no streaming). Used as a fallback."""
    agent = _get_agent()
    result = analyze_opportunity(agent, opportunity)
    msg = result.message
    # AgentResult.message is a dict like {"role": ..., "content": [{"text": ...}]}
    if isinstance(msg, dict):
        parts = msg.get("content", [])
        return "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    return str(msg)


def stream_analysis(opportunity: str) -> Iterator[dict]:
    """Dispatch to the configured backend."""
    if config.AGENT_BACKEND == "agentcore" and config.AGENTCORE_RUNTIME_ARN:
        # Managed AgentCore path (see agentcore_client.stream_agentcore). Falls back to
        # the in-process Strands agent if the managed call fails, so the UI never breaks.
        try:
            from .agentcore_client import stream_agentcore

            yield from stream_agentcore(opportunity)
            return
        except Exception:
            pass
    yield from stream_analysis_local(opportunity)
