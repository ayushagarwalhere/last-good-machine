"""Authoritative incident stores and fail-closed guard refresh."""

import json
from pathlib import Path

from .common import LGMError, atomic_json, now, relative_path, valid_id


def validate_record(record):
    if not isinstance(record, dict) or record.get("schema") != 1:
        raise LGMError("Invalid authoritative incident record")
    valid_id(record.get("id"))
    guard = record.get("guard")
    if (
        not isinstance(guard, dict)
        or guard.get("incident_id") != record["id"]
        or guard.get("status") not in {"active", "disabled"}
    ):
        raise LGMError("Invalid incident guard")
    valid_id(guard.get("id"))
    relative_path(guard.get("resource"))
    if guard["status"] == "active" and record.get("status") != "applied":
        raise LGMError("Only successfully applied incidents can activate guards")
    return record


class LocalMemory:
    kind = "local-simulation"

    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def list(self):
        return [
            validate_record(json.loads(path.read_text(encoding="utf-8")))
            for path in sorted(self.root.glob("incident-*.json"))
        ]

    def get(self, key):
        valid_id(key)
        path = self.root / (key + ".json")
        if not path.is_file():
            raise LGMError("Authoritative incident is missing")
        return validate_record(json.loads(path.read_text(encoding="utf-8")))

    def put(self, record):
        validate_record(record)
        path = self.root / (record["id"] + ".json")
        if path.exists() and self.get(record["id"]) != record:
            raise LGMError(
                "Authoritative memory changed; refusing to overwrite or reactivate it"
            )
        atomic_json(path, record)
        return record["id"]

    def disable(self, key):
        record = self.get(key)
        record["guard"]["status"] = "disabled"
        record["updated_at"] = now()
        atomic_json(self.root / (record["id"] + ".json"), record)


class MemoryManager:
    def __init__(self, store, authority):
        self.store, self.authority = store, authority
        self.semantic = None  # set by Application when Pinecone is connected

    def retire(self, guard, why):
        """Box turned a guard off: retire its incident in Pinecone too. Best effort, Box decides."""
        if not hasattr(self.semantic, "retire"):
            return None
        try:
            done = self.semantic.retire(guard["incident_id"], why)
        except Exception:
            done = {"visible": False, "error": "Pinecone unavailable"}
        self.store.event(
            "integrations",
            "pinecone_retire",
            {"incident_id": guard["incident_id"], "why": why[:200], "result": done},
        )
        return done

    def revive(self, guard):
        """Box turned a guard back on: mark its incident active in Pinecone again. Best effort."""
        if not hasattr(self.semantic, "revive"):
            return None
        try:
            done = self.semantic.revive(guard["incident_id"])
        except Exception:
            done = {"visible": False, "error": "Pinecone unavailable"}
        self.store.event(
            "integrations",
            "pinecone_revive",
            {"incident_id": guard["incident_id"], "result": done},
        )
        return done

    def refresh(self):
        try:
            previous = self.store.get("settings", "memory")
        except LGMError:
            previous = {"guards": [], "last_success_at": None}
        try:
            records = self.authority.list()
            if len({record["id"] for record in records}) != len(records):
                raise LGMError("Duplicate authoritative incident IDs")
            guards = [validate_record(record)["guard"] for record in records]
            state = {
                "guards": guards,
                "last_success_at": now(),
                "attempted_at": now(),
                "stale": False,
                "source": self.authority.kind,
                "error": None,
            }
            was = {g["id"]: g["status"] for g in previous.get("guards", [])}
            for guard in guards:
                if guard["status"] != "active" and was.get(guard["id"]) == "active":
                    self.retire(guard, guard.get("decided_by") or "guard off in Box")
                elif guard["status"] == "active" and was.get(guard["id"]) == "disabled":
                    self.revive(guard)
        except Exception:
            state = dict(
                previous,
                stale=True,
                attempted_at=now(),
                source=self.authority.kind,
                error="Authoritative memory refresh failed",
            )
        self.store.put("settings", "memory", state)
        return state

    def publish(self, record):
        self.authority.put(validate_record(record))
        return self.refresh()

    def disable(self, key):
        self.authority.disable(key)
        self.retire({"incident_id": key}, "turned off from LGM")
        # Deliberately do not refresh here: the UI can show the cached guard until
        # the next successful refresh, matching the Box lifecycle.

    def cached(self):
        try:
            return self.store.get("settings", "memory")
        except LGMError:
            return {
                "guards": [],
                "last_success_at": None,
                "stale": True,
                "source": self.authority.kind,
            }
