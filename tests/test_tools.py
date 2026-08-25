"""Unit tests for storage + the four tools, running against the local JSON backend."""
import os
import tempfile

import pytest


@pytest.fixture(autouse=True)
def isolated_runtime(monkeypatch):
    """Point the local store at a fresh temp dir for each test."""
    tmp = tempfile.mkdtemp()
    from idea_garden import config, storage

    monkeypatch.setattr(config, "USE_DYNAMODB", False)
    monkeypatch.setattr(config, "RUNTIME_DIR", tmp)
    monkeypatch.setattr(config, "LOCAL_SEEDS_FILE", os.path.join(tmp, "seeds.json"))
    monkeypatch.setattr(config, "LOCAL_BLOOMS_FILE", os.path.join(tmp, "blooms.json"))
    storage.reset_store()
    yield
    storage.reset_store()


def test_seeds_loaded_from_canonical():
    from idea_garden.tools import search_garden

    results = search_garden("anything")
    assert len(results) == 5
    titles = {r["title"] for r in results}
    assert "Edge Multimodal AI" in titles


def test_search_ranks_relevant_first():
    from idea_garden.tools import search_garden

    results = search_garden("offline edge vision without cloud connectivity")
    # Edge Multimodal AI should be the top hit for this query.
    assert results[0]["title"] == "Edge Multimodal AI"
    assert results[0]["relevance"] > 0


def test_get_seed_details_found_and_missing():
    from idea_garden.tools import get_seed_details

    seed = get_seed_details("seed-edge-multimodal-ai")
    assert seed["title"] == "Edge Multimodal AI"
    assert seed["lifecycle_state"] == "DORMANT"

    missing = get_seed_details("seed-does-not-exist")
    assert "error" in missing


def test_update_lifecycle_dormant_to_reactivated():
    from idea_garden.tools import get_seed_details, update_seed_lifecycle

    updated = update_seed_lifecycle(
        "seed-edge-multimodal-ai", "REACTIVATED", "Offline challenge makes it relevant."
    )
    assert updated["lifecycle_state"] == "REACTIVATED"
    assert updated["previous_lifecycle_state"] == "DORMANT"

    # persisted
    again = get_seed_details("seed-edge-multimodal-ai")
    assert again["lifecycle_state"] == "REACTIVATED"


def test_update_lifecycle_rejects_bad_state_and_empty_reasoning():
    from idea_garden.tools import update_seed_lifecycle

    assert "error" in update_seed_lifecycle("seed-ai-security", "BOGUS", "x")
    assert "error" in update_seed_lifecycle("seed-ai-security", "REACTIVATED", "  ")
    assert "error" in update_seed_lifecycle("nope", "REACTIVATED", "reason")


def test_record_and_list_bloom():
    from idea_garden.storage import get_store
    from idea_garden.tools import record_bloom

    bloom = record_bloom(
        seed_ids=["seed-robot-assistant", "seed-edge-multimodal-ai"],
        opportunity="Offline autonomous AI challenge",
        proposed_concept="Offline Autonomous Robot Assistant",
        reasoning="Robotics + local multimodal inference fit an offline autonomy need.",
        reuse_estimate="Existing robotics and agent concepts",
        new_work="Offline model integration and simulator connection",
    )
    assert bloom["bloom_id"].startswith("bloom-")
    assert bloom["status"] == "PROPOSED"
    assert "created_at" in bloom

    blooms = get_store().list_blooms()
    assert len(blooms) == 1
    assert blooms[0]["proposed_concept"] == "Offline Autonomous Robot Assistant"
