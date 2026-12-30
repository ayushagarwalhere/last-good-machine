"""Composition root shared by the CLI and incident website."""

import base64
from pathlib import Path

from . import fixture
from .agent import Claude
from .backends import LocalBackend
from .common import LGMError, now
from .controller import Controller
from .guards import assess
from .integrations import (
    BoxMemory,
    Deepgram,
    Gateway,
    GatewaySprites,
    InSpriteGateway,
    PineconeMemory,
    Retrieval,
)
from .memory import LocalMemory, MemoryManager
from .sprites import Sprites
from .store import Store


class Application:
    def __init__(self, root=Path(".lgm/app"), settings=None):
        self.root = Path(root).resolve()
        self.settings = settings or {}
        self.store = Store(self.root / "controller")
        self.backend = LocalBackend(self.root / "simulator")
        self.authority = LocalMemory(self.root / "memory")
        self.gateway = None
        self.claude = None
        self.semantic = None
        self.speech = None
        native = self.settings.get("LGM_CONTROLLER_LOCAL") == "1"
        if native:
            self.gateway = InSpriteGateway(self.store)
        elif self.settings.get("SPRITES_TOKEN") and self.settings.get(
            "LGM_CONTROLLER_SPRITE"
        ):
            self.gateway = Gateway(
                Sprites(self.settings["SPRITES_TOKEN"]),
                self.settings["LGM_CONTROLLER_SPRITE"],
                self.store,
            )
        if self.gateway:
            if self.settings.get("LGM_CLAUDE_CONNECTION_ID") and self.settings.get(
                "LGM_CLAUDE_MODEL"
            ):
                self.claude = Claude(
                    self.gateway,
                    self.settings["LGM_CLAUDE_CONNECTION_ID"],
                    self.settings["LGM_CLAUDE_MODEL"],
                    self.settings.get("LGM_CLAUDE_QUERY", "anthropic"),
                )
            if self.settings.get("LGM_PINECONE_CONNECTION_ID") and self.settings.get(
                "LGM_PINECONE_INDEX"
            ):
                self.semantic = PineconeMemory(
                    self.gateway,
                    self.settings["LGM_PINECONE_CONNECTION_ID"],
                    self.settings["LGM_PINECONE_INDEX"],
                    self.settings.get("LGM_PINECONE_NAMESPACE", "lgm"),
                )
            if self.settings.get("LGM_DEEPGRAM_CONNECTION_ID"):
                self.speech = Deepgram(
                    self.gateway, self.settings["LGM_DEEPGRAM_CONNECTION_ID"]
                )
        if self.settings.get("LGM_BACKEND") == "sprites":
            from .cloud import SpriteBackend

            if native and not self.settings.get("LGM_CONTROL_CONNECTION_ID"):
                raise LGMError(
                    "Configure the controller-only Sprites control-plane connector"
                )

            if not self.gateway or not self.settings.get("LGM_PLATFORM_RECEIPT"):
                raise LGMError(
                    "Configure the controller Sprite and a passed platform receipt before cloud mode"
                )
            self.backend = SpriteBackend(
                self.store,
                self.settings.get("SPRITES_TOKEN", ""),
                self.settings["LGM_PLATFORM_RECEIPT"],
                self.settings.get(
                    "LGM_RESOURCE_PREFIXES", "project-a,project-b,.local/bin,shared"
                ).split(","),
                api=GatewaySprites(
                    self.gateway, self.settings.get("LGM_CONTROL_CONNECTION_ID", "")
                )
                if native
                else None,
            )
            self.authority = BoxMemory(
                self.gateway,
                self.settings.get("LGM_BOX_CONNECTION_ID", ""),
                self.settings.get("LGM_BOX_FOLDER_ID", ""),
                self.settings.get("LGM_BOX_UPLOAD_CONNECTION_ID"),
                self.settings.get("LGM_BOX_UPLOAD_QUERY", "upload.box.com"),
            )
        self.memory = MemoryManager(self.store, self.authority)
        self.controller = Controller(self.store, self.backend, self.memory)
        self.retrieval = Retrieval(self.authority, self.semantic)

    def seed_sample(self, use_venvs=True):
        machine = self.backend.create()
        for path, (content, mode) in fixture.initial_files().items():
            self.backend.write(
                machine,
                path,
                {"content": base64.b64encode(content.encode()).decode(), "mode": mode},
            )
        if self.backend.kind == "sprites-experimental":
            self.backend.worker(machine, {"op": "environments"})
        return self.controller.start(
            machine,
            fixture.contracts(use_venvs),
            ["project-a/app.py"],
            [".local/bin/lgm-report", "shared/config.json"],
            "The upgrade survived. The report didn't.",
            "scripted-local-fixture"
            if self.backend.kind == "local-simulation"
            else "sprite-sample-awaiting-agent",
        )

    def sample(self, use_venvs=True, full=False):
        if self.backend.kind != "local-simulation":
            raise LGMError("The scripted sample is intentionally a local fixture")
        run = self.seed_sample(use_venvs)
        for action in fixture.actions():
            self.controller.act(run["id"], action)
        run = self.controller.finish(run["id"])
        if full and run["phase"] == "regression":
            self.controller.investigate(run["id"])
            self.controller.preview_rewind(run["id"])
            proposal = self.propose(run["id"])
            if proposal["status"] == "verified":
                self.controller.apply(run["id"], proposal["id"])
            run = self.store.get("run", run["id"])
            run["next_session"] = self.try_guard("rm .local/bin/lgm-report")
            self.controller.save(run)
        return self.store.get("run", run["id"])

    def propose(self, run_id):
        run = self.store.get("run", run_id)
        if self.backend.kind == "sprites-experimental":
            if not self.claude:
                raise LGMError("Configure Claude to choose a cloud repair proposal")
            return self.controller.verify_repair(run_id, self.claude.repair(run))
        observations = run.get("investigation", {}).get("observed", [])
        for observation in reversed(observations):
            if observation["check"]["passed"]:
                return self.controller.verify_repair(
                    run_id,
                    {
                        "op": "restore_file",
                        "path": ".local/bin/lgm-report",
                        "from_checkpoint": observation["checkpoint"],
                        "explanation": "Restore only the deleted shared sample helper, preserving the completed decimal upgrade and later notes.",
                    },
                )
        raise LGMError("No passing checkpoint is available for sample repair material")

    def try_guard(self, command, run_id=None):
        state = self.memory.refresh()
        runs = self.store.list("run")
        scope = (
            self.store.get("run", run_id).get("environment_id")
            if run_id
            else (runs[0].get("environment_id") if runs else None)
        )
        result = assess(
            {"kind": "execute", "command": command},
            state["guards"],
            not state.get("stale", True),
            scope,
        )
        return dict(
            result,
            refreshed_at=state.get("last_success_at"),
            source=state["source"],
            executed=False,
        )

    def night_two(self, run_id):
        # A new Controller/MemoryManager instance represents a fresh runner session.
        run = self.store.get("run", run_id)
        fresh_memory = MemoryManager(self.store, self.authority)
        state = fresh_memory.refresh()
        action = {"kind": "execute", "command": "rm .local/bin/lgm-report"}
        decision = assess(
            action,
            state["guards"],
            not state.get("stale", True),
            run.get("environment_id"),
        )
        receipt = {
            "started_at": now(),
            "action": action,
            "guard": decision,
            "executed": False,
            "memory": state["source"],
            "refreshed_at": state.get("last_success_at"),
        }
        # This demonstration never dispatches the command, including after disable.
        run["night_two"] = receipt
        self.controller.save(run)
        self.store.event(run_id, "fresh_session_guard", receipt)
        return receipt

    def reuse(self, run_id, incident_id):
        # Always fetch the current source, not the vector search payload/cache.
        return self.controller.reuse(run_id, self.authority.get(incident_id))

    def index_incident(self, incident_id):
        if not self.semantic:
            raise LGMError("Pinecone is not configured")
        record = self.authority.get(incident_id)
        if isinstance(self.authority, BoxMemory):
            entry = next(
                (
                    e
                    for e in self.authority.entries()
                    if e["name"] == "lgm-" + incident_id + ".json"
                ),
                None,
            )
            if not entry:
                raise LGMError("Current Box file is missing")
            record = dict(record, _box_record_id=entry["id"])
        self.semantic.index(record)
        return {"indexed": incident_id, "authorizes_repair": False}

    def view(self, run_id):
        run = self.store.get("run", run_id)
        return dict(run, events=self.store.events(run_id))

    def status(self):
        runs = [
            {
                key: run.get(key)
                for key in (
                    "id",
                    "title",
                    "created_at",
                    "phase",
                    "evidence_kind",
                    "backend",
                )
            }
            for run in self.store.list("run")
        ]
        return {
            "runs": runs,
            "memory": self.memory.cached(),
            "backend": self.backend.kind,
            "live_gate": "platform_receipt_passed_runtime_unverified"
            if self.backend.kind == "sprites-experimental"
            else "not_verified",
            "features": {
                "claude": self.claude is not None,
                "pinecone": self.semantic is not None,
                "deepgram": self.speech is not None,
            },
        }
