"""The four Idea Garden Agent tools.

Each is a plain Python function decorated with Strands' @tool. The agent decides
when to call them. All tools go through the storage abstraction, so they work
identically against local JSON or DynamoDB.
"""
from __future__ import annotations

import datetime as _dt
import uuid
from typing import Any

from strands import tool

from .storage import VALID_LIFECYCLE_STATES, get_store


_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "can", "are", "build", "system",
    "able", "should", "its", "all", "any", "new", "using", "make",
}


def _score(seed: dict[str, Any], query: str) -> int:
    """Lightweight relevance score across text fields, with field weighting.

    The agent does the deep semantic reasoning; this just narrows and ranks candidates.
    Weighting: tags/title/capabilities carry more signal than the free-text description,
    and multi-word phrase overlaps (e.g. "cloud connectivity") are rewarded.
    """
    q = query.lower()
    terms = {
        t for t in q.replace(",", " ").replace(".", " ").split()
        if len(t) > 2 and t not in _STOPWORDS
    }

    high_signal = " ".join(
        [seed.get("title", ""), " ".join(seed.get("tags", [])),
         " ".join(seed.get("capabilities", []))]
    ).lower()
    low_signal = " ".join(
        [seed.get("description", ""), " ".join(seed.get("potential_applications", []))]
    ).lower()

    score = 0
    for t in terms:
        if t in high_signal:
            score += 2
        elif t in low_signal:
            score += 1

    # Reward adjacent bigram phrase matches (stronger relational signal).
    q_words = [w for w in q.replace(",", " ").replace(".", " ").split() if len(w) > 2]
    combined = high_signal + " " + low_signal
    for a, b in zip(q_words, q_words[1:]):
        if f"{a} {b}" in combined:
            score += 3
    return score


@tool
def search_garden(query: str) -> list[dict[str, Any]]:
    """Search the Idea Garden for existing seeds (ideas/projects) relevant to a topic or opportunity.

    Use this first when a new opportunity arrives, to find candidate ideas to reason about.

    Args:
        query: A topic, opportunity summary, or set of keywords to search for.

    Returns:
        A list of matching seeds, each with: seed_id, title, description, tags,
        lifecycle_state, and a relevance score. Sorted most-relevant first. If nothing
        scores, all seeds are returned so the agent can still reason over the full garden.
    """
    store = get_store()
    seeds = store.list_seeds()
    scored = [(s, _score(s, query)) for s in seeds]
    matches = [s for s, sc in scored if sc > 0]
    if not matches:
        matches = seeds  # fall back to full garden so the agent always has context
        scored_map = {s["id"]: 0 for s in seeds}
    else:
        scored_map = {s["id"]: sc for s, sc in scored}
    matches = sorted(matches, key=lambda s: scored_map.get(s["id"], 0), reverse=True)
    return [
        {
            "seed_id": s["id"],
            "title": s["title"],
            "description": s["description"],
            "tags": s.get("tags", []),
            "lifecycle_state": s.get("lifecycle_state"),
            "relevance": scored_map.get(s["id"], 0),
        }
        for s in matches
    ]


@tool
def get_seed_details(seed_id: str) -> dict[str, Any]:
    """Retrieve the complete details of a single seed (idea/project) by its id.

    Use this after search_garden to inspect capabilities and potential applications
    before deciding whether a seed is relevant or should be reactivated.

    Args:
        seed_id: The id of the seed (e.g. "seed-edge-multimodal-ai").

    Returns:
        The full seed record, or an {"error": ...} object if not found.
    """
    seed = get_store().get_seed(seed_id)
    if seed is None:
        return {"error": f"No seed found with id '{seed_id}'"}
    return seed


@tool
def record_bloom(
    seed_ids: list[str],
    opportunity: str,
    proposed_concept: str,
    reasoning: str,
    reuse_estimate: str,
    new_work: str,
) -> dict[str, Any]:
    """Save a proposed Bloom: a new concept formed by cross-pollinating seeds against an opportunity.

    Call this once you have identified which seeds combine, why, and what is reusable vs new.

    Args:
        seed_ids: The ids of the seeds combined in this Bloom.
        opportunity: The opportunity/signal that triggered the Bloom.
        proposed_concept: The proposed new concept, in one or two sentences.
        reasoning: Why these seeds belong together and why this is relevant now.
        reuse_estimate: What existing work can be reused.
        new_work: What additional work is required.

    Returns:
        The stored Bloom record, including its generated bloom_id and created_at.
    """
    bloom = {
        "bloom_id": f"bloom-{uuid.uuid4().hex[:12]}",
        "seed_ids": seed_ids,
        "opportunity": opportunity,
        "proposed_concept": proposed_concept,
        "reasoning": reasoning,
        "reuse_estimate": reuse_estimate,
        "new_work": new_work,
        "status": "PROPOSED",
        "created_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
    }
    return get_store().record_bloom(bloom)


@tool
def update_seed_lifecycle(seed_id: str, new_state: str, reasoning: str) -> dict[str, Any]:
    """Update a seed's lifecycle state (e.g. DORMANT -> REACTIVATED).

    Only call this when you can clearly explain why the state should change — for
    example, when a dormant idea becomes relevant because of a new opportunity.

    Args:
        seed_id: The id of the seed to update.
        new_state: One of ACTIVE, DORMANT, REACTIVATED, GROWING, ARCHIVED.
        reasoning: A short explanation justifying the transition.

    Returns:
        The updated seed record, or an {"error": ...} object on invalid input.
    """
    new_state = new_state.upper().strip()
    if new_state not in VALID_LIFECYCLE_STATES:
        return {
            "error": f"Invalid lifecycle state '{new_state}'. "
            f"Valid states: {sorted(VALID_LIFECYCLE_STATES)}"
        }
    if not reasoning or not reasoning.strip():
        return {"error": "A non-empty 'reasoning' is required to change lifecycle state."}
    updated = get_store().update_seed_lifecycle(seed_id, new_state, reasoning)
    if updated is None:
        return {"error": f"No seed found with id '{seed_id}'"}
    return updated


# Convenient list for registering with the agent.
ALL_TOOLS = [search_garden, get_seed_details, record_bloom, update_seed_lifecycle]
