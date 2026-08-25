"""Optional AgentCore backend for the Idea Garden Agent.

When the agent is deployed to a managed Amazon Bedrock AgentCore Runtime, the Streamlit
UI can invoke it here instead of running the Strands loop in-process. Selection is via
config.AGENT_BACKEND == "agentcore" and a configured AGENTCORE_RUNTIME_ARN (runtime ARN).

This module is imported lazily by invoke.py and is a no-op unless a runtime ARN is set,
so the project runs fully without AgentCore. It uses the AgentCore data plane:
  - client: boto3 "bedrock-agentcore"
  - call:   invoke_agent_runtime(agentRuntimeArn=..., runtimeSessionId=..., payload=...)
  - response: either a JSON body ({"result": "..."}) or a text/event-stream of
    `data: <chunk>` lines, depending on how the entrypoint responds.

Deployment path: see scripts/deploy_agentcore.py (starter toolkit configure+launch),
which returns the runtime ARN to set as AGENTCORE_RUNTIME_ARN.
"""
from __future__ import annotations

import json
import uuid
from typing import Iterator

from . import config


def _session_id() -> str:
    # runtimeSessionId must be 33+ chars; "idea-garden-" (12) + uuid4 hex (32) = 44.
    return "idea-garden-" + uuid.uuid4().hex


def _analysis_prompt(opportunity: str) -> str:
    return (
        "A new opportunity has appeared. Analyze my Idea Garden and identify anything "
        "that may be relevant, reactivate dormant ideas that now matter, and propose a "
        "Potential Bloom.\n\nOPPORTUNITY:\n"
        f"{opportunity}"
    )


def _iter_response(response) -> Iterator[str]:
    """Yield text chunks from an invoke_agent_runtime response, handling both
    streaming (text/event-stream) and buffered (application/json) content types."""
    content_type = response.get("contentType", "") or ""
    body = response.get("response")

    if "text/event-stream" in content_type:
        # Server-Sent Events: lines prefixed with "data: ".
        for raw in body.iter_lines(chunk_size=10):
            if not raw:
                continue
            line = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw
            if line.startswith("data: "):
                line = line[6:]
            yield line
        return

    # Buffered response: read the whole body, then extract text.
    if hasattr(body, "read"):
        data = body.read()
    else:
        data = b"".join(chunk for chunk in body) if body is not None else b"{}"
    text = data.decode("utf-8") if isinstance(data, (bytes, bytearray)) else str(data)

    try:
        parsed = json.loads(text)
    except (ValueError, TypeError):
        yield text
        return

    if isinstance(parsed, dict):
        # Entrypoint returns {"result": "..."} (or {"error": "..."}).
        yield parsed.get("result") or parsed.get("error") or json.dumps(parsed)
    else:
        yield str(parsed)


def stream_agentcore(opportunity: str) -> Iterator[dict]:
    """Invoke the managed AgentCore Runtime and yield UI events.

    Yields the same event shape as the local backend:
      {"type": "text", "data": "..."}
    """
    if not config.AGENTCORE_RUNTIME_ARN:
        raise RuntimeError(
            "AGENTCORE_RUNTIME_ARN is not set; cannot use the agentcore backend."
        )

    import boto3

    client = boto3.client("bedrock-agentcore", region_name=config.AWS_REGION)

    response = client.invoke_agent_runtime(
        agentRuntimeArn=config.AGENTCORE_RUNTIME_ARN,
        runtimeSessionId=_session_id(),
        qualifier="DEFAULT",
        payload=json.dumps({"prompt": _analysis_prompt(opportunity)}).encode("utf-8"),
    )

    for chunk in _iter_response(response):
        if chunk:
            yield {"type": "text", "data": chunk}
