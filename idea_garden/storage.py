"""Storage abstraction for Garden seeds and Blooms.

Two backends implement the same interface:
- LocalStore: JSON files under a runtime dir (offline dev + deterministic demo).
- DynamoStore: Amazon DynamoDB (production / AWS deployment).

Selection is driven by config.USE_DYNAMODB. The rest of the app only ever calls
`get_store()` and never cares which backend is active.
"""
from __future__ import annotations

import json
import os
import threading
from typing import Any, Optional

from . import config


class BaseStore:
    """Interface shared by all backends."""

    # --- seeds ---
    def list_seeds(self) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_seed(self, seed_id: str) -> Optional[dict[str, Any]]:
        raise NotImplementedError

    def update_seed_lifecycle(self, seed_id: str, new_state: str, reasoning: str) -> Optional[dict[str, Any]]:
        raise NotImplementedError

    def put_seed(self, seed: dict[str, Any]) -> None:
        raise NotImplementedError

    # --- blooms ---
    def record_bloom(self, bloom: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    def list_blooms(self) -> list[dict[str, Any]]:
        raise NotImplementedError


VALID_LIFECYCLE_STATES = {"ACTIVE", "DORMANT", "REACTIVATED", "GROWING", "ARCHIVED"}


# --------------------------------------------------------------------------- #
# Local JSON-file backend
# --------------------------------------------------------------------------- #
class LocalStore(BaseStore):
    """File-backed store. Thread-safe for the single-process Streamlit/demo use."""

    _lock = threading.Lock()

    def __init__(self) -> None:
        os.makedirs(config.RUNTIME_DIR, exist_ok=True)
        if not os.path.exists(config.LOCAL_SEEDS_FILE):
            self.reset_seeds()
        if not os.path.exists(config.LOCAL_BLOOMS_FILE):
            self._write(config.LOCAL_BLOOMS_FILE, [])

    # -- helpers --
    @staticmethod
    def _read(path: str) -> list[dict[str, Any]]:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)

    @staticmethod
    def _write(path: str, data: Any) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)

    def reset_seeds(self) -> None:
        """Restore seeds to the canonical seed file (used by the deterministic demo)."""
        with self._lock:
            with open(config.SEEDS_SEED_FILE, "r", encoding="utf-8") as fh:
                canonical = json.load(fh)
            self._write(config.LOCAL_SEEDS_FILE, canonical)

    # -- seeds --
    def list_seeds(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._read(config.LOCAL_SEEDS_FILE)

    def get_seed(self, seed_id: str) -> Optional[dict[str, Any]]:
        for seed in self.list_seeds():
            if seed["id"] == seed_id:
                return seed
        return None

    def put_seed(self, seed: dict[str, Any]) -> None:
        with self._lock:
            seeds = self._read(config.LOCAL_SEEDS_FILE)
            seeds = [s for s in seeds if s["id"] != seed["id"]]
            seeds.append(seed)
            self._write(config.LOCAL_SEEDS_FILE, seeds)

    def update_seed_lifecycle(self, seed_id: str, new_state: str, reasoning: str) -> Optional[dict[str, Any]]:
        with self._lock:
            seeds = self._read(config.LOCAL_SEEDS_FILE)
            updated = None
            for seed in seeds:
                if seed["id"] == seed_id:
                    seed["previous_lifecycle_state"] = seed.get("lifecycle_state")
                    seed["lifecycle_state"] = new_state
                    seed["lifecycle_reasoning"] = reasoning
                    updated = seed
                    break
            if updated is not None:
                self._write(config.LOCAL_SEEDS_FILE, seeds)
            return updated

    # -- blooms --
    def record_bloom(self, bloom: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            blooms = self._read(config.LOCAL_BLOOMS_FILE)
            blooms.append(bloom)
            self._write(config.LOCAL_BLOOMS_FILE, blooms)
            return bloom

    def list_blooms(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._read(config.LOCAL_BLOOMS_FILE)


# --------------------------------------------------------------------------- #
# DynamoDB backend
# --------------------------------------------------------------------------- #
class DynamoStore(BaseStore):
    """Amazon DynamoDB backed store."""

    def __init__(self) -> None:
        import boto3  # imported lazily so offline dev needs no boto3 configured

        self._ddb = boto3.resource("dynamodb", region_name=config.AWS_REGION)
        self._seeds = self._ddb.Table(config.SEEDS_TABLE)
        self._blooms = self._ddb.Table(config.BLOOMS_TABLE)

    # -- seeds --
    def list_seeds(self) -> list[dict[str, Any]]:
        resp = self._seeds.scan()
        items = resp.get("Items", [])
        while "LastEvaluatedKey" in resp:
            resp = self._seeds.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
            items.extend(resp.get("Items", []))
        return items

    def get_seed(self, seed_id: str) -> Optional[dict[str, Any]]:
        resp = self._seeds.get_item(Key={"id": seed_id})
        return resp.get("Item")

    def put_seed(self, seed: dict[str, Any]) -> None:
        self._seeds.put_item(Item=seed)

    def update_seed_lifecycle(self, seed_id: str, new_state: str, reasoning: str) -> Optional[dict[str, Any]]:
        existing = self.get_seed(seed_id)
        if existing is None:
            return None
        resp = self._seeds.update_item(
            Key={"id": seed_id},
            UpdateExpression=(
                "SET lifecycle_state = :ns, "
                "previous_lifecycle_state = :ps, "
                "lifecycle_reasoning = :r"
            ),
            ExpressionAttributeValues={
                ":ns": new_state,
                ":ps": existing.get("lifecycle_state"),
                ":r": reasoning,
            },
            ReturnValues="ALL_NEW",
        )
        return resp.get("Attributes")

    # -- blooms --
    def record_bloom(self, bloom: dict[str, Any]) -> dict[str, Any]:
        self._blooms.put_item(Item=bloom)
        return bloom

    def list_blooms(self) -> list[dict[str, Any]]:
        resp = self._blooms.scan()
        items = resp.get("Items", [])
        while "LastEvaluatedKey" in resp:
            resp = self._blooms.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
            items.extend(resp.get("Items", []))
        return items


# --------------------------------------------------------------------------- #
# Factory
# --------------------------------------------------------------------------- #
_store_singleton: Optional[BaseStore] = None


def get_store() -> BaseStore:
    """Return the configured store (singleton)."""
    global _store_singleton
    if _store_singleton is None:
        _store_singleton = DynamoStore() if config.USE_DYNAMODB else LocalStore()
    return _store_singleton


def reset_store() -> None:
    """Clear the singleton (used by tests to switch backends)."""
    global _store_singleton
    _store_singleton = None
