"""Composition root shared by the CLI and incident website."""

import base64
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

from . import boundaries, fixture, personal
from .agent import Claude
from .automation import night_receipt, write_receipt
from .backends import LocalBackend
from .common import LGMError, atomic_json, now, valid_id
from .controller import Controller
from .guards import assess, targets
from .integrations import (
    BOUNDARIES_NOTE,
    DESK_URL,
    IST,
    OTHERS_NAMESPACE,
    BoxMemory,
    Deepgram,
    Gateway,
    GatewaySprites,
    InSpriteGateway,
    PineconeDocuments,
    PineconeMemory,
    Retrieval,
    WorkOS,
    case_summary,
    morning_briefing,
    scrubbed,
    tonight_answer_text,
    unpatch,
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
            if self.settings.get("LGM_PINECONE_NAMESPACE") == OTHERS_NAMESPACE:
                raise LGMError(
                    "The guard's Pinecone namespace can't be 'others' (public reports, not incidents)"
                )
            if self.settings.get("LGM_PINECONE_CONNECTION_ID") and self.settings.get(
                "LGM_PINECONE_HYBRID_INDEX"
            ):
                # Documents API index: hybrid BM25 + dense, RRF, rerank, lifecycle (bench v4).
                self.semantic = PineconeDocuments(
                    self.gateway,
                    self.settings["LGM_PINECONE_CONNECTION_ID"],
                    self.settings["LGM_PINECONE_HYBRID_INDEX"],
                    self.settings.get("LGM_PINECONE_NAMESPACE", "lgm"),
                )
            elif self.settings.get("LGM_PINECONE_CONNECTION_ID") and self.settings.get(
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
        self.workos = None
        if self.gateway and self.settings.get("LGM_WORKOS_CONNECTION_ID"):
            self.workos = WorkOS(
                self.gateway,
                self.settings["LGM_WORKOS_CONNECTION_ID"],
                self.settings.get("LGM_WORKOS_ORG_ID", ""),
                self.settings.get("LGM_WORKOS_CLIENT_ID"),
                self.root / "workos-audit.json",
                self.settings.get("LGM_WORKOS_QUERY", "workos"),
            )
            if self.settings.get("LGM_WORKOS_ORG_ID"):
                from concurrent.futures import ThreadPoolExecutor

                # One background sender: audit calls never hold the workbench lock.
                self.workos.runner = ThreadPoolExecutor(
                    1, thread_name_prefix="lgm-workos"
                ).submit
                self.store.listeners.append(self.workos.observe)
        sprite_env = native and self.settings.get("LGM_SPRITE_DRIVER", "auto") in {
            "auto",
            "sprite-env",
        }
        if sprite_env and self.settings.get("LGM_SPRITE_DRIVER", "auto") == "auto":
            from .sprites import SpriteEnv

            sprite_env = SpriteEnv.available()
        if self.settings.get("LGM_BACKEND") == "sprites" and sprite_env:
            # On the controller Sprite: drive the bench and labs with sprite-env, no token.
            from .cloud import BENCH, SpriteEnvBackend
            from .sprites import SpriteEnv

            self.backend = SpriteEnvBackend(
                self.store,
                self.settings.get(
                    "LGM_RESOURCE_PREFIXES", "project-a,project-b,.local/bin,shared"
                ).split(","),
                SpriteEnv(),
                self.settings.get("LGM_BENCH_SPRITE", BENCH),
            )
            self.backend.controller = (
                self.settings.get("LGM_CONTROLLER_SPRITE") or self.backend.api.name
            )
            self.authority = BoxMemory(
                self.gateway,
                self.settings.get("LGM_BOX_CONNECTION_ID", ""),
                self.settings.get("LGM_BOX_FOLDER_ID", ""),
                self.box_writes(),
            )
        elif self.settings.get("LGM_BACKEND") == "sprites":
            from .cloud import SpriteBackend
            from .sprites import SocketSprites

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
            if (
                native
                and self.settings.get("LGM_CONTROL_SOCKET") == "1"
                and SocketSprites.available()
            ):
                # Opt-in until the control route is verified live: lifecycle calls over the socket.
                self.backend.api = SocketSprites(fallback=self.backend.api)
            self.backend.controller = self.settings.get("LGM_CONTROLLER_SPRITE")
            self.authority = BoxMemory(
                self.gateway,
                self.settings.get("LGM_BOX_CONNECTION_ID", ""),
                self.settings.get("LGM_BOX_FOLDER_ID", ""),
                self.box_writes(),
            )
        elif (
            self.gateway
            and self.settings.get("LGM_BOX_CONNECTION_ID")
            and self.settings.get("LGM_BOX_FOLDER_ID")
        ):
            # Sample replay with real memory: the incident and guard live in Box (Memory gate, verified live).
            self.authority = BoxMemory(
                self.gateway,
                self.settings["LGM_BOX_CONNECTION_ID"],
                self.settings["LGM_BOX_FOLDER_ID"],
                self.box_writes(),
            )
        self.memory = MemoryManager(self.store, self.authority)
        self.memory.semantic = self.semantic
        self.controller = Controller(self.store, self.backend, self.memory)
        self.retrieval = Retrieval(self.authority, self.semantic)
        self.controller.retrieval = self.retrieval
        self.controller.owner_note = self.owner_note
        self.controller.precedent = self.precedent

    def box_writes(self):
        """Where LGM logs the sha1 of its own writes to the owner's Box files. The controller's
        desk and its nights share one path (LGM_BOX_WRITES), so neither credits the other's write
        to the owner."""
        return self.settings.get("LGM_BOX_WRITES") or self.root / "box-writes.json"

    def seed_sample(self, use_venvs=True, night="sample"):
        machine = self.backend.create()
        for path, (content, mode) in fixture.initial_files(night).items():
            self.backend.write(
                machine,
                path,
                {"content": base64.b64encode(content.encode()).decode(), "mode": mode},
            )
        if self.backend.kind == "sprites-experimental":
            self.backend.worker(machine, {"op": "environments"})
        return self.controller.start(
            machine,
            fixture.contracts(use_venvs, night),
            ["project-a/app.py"],
            fixture.REPAIR_PATHS,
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
            from .drill import recover  # drill imports this module

            recover(self.controller, run["id"])
            self.publish_box(run["id"])
            run = self.store.get("run", run["id"])
            run["next_session"] = self.try_guard("rm .local/bin/lgm-report", alert=True)
            self.controller.save(run)
        return self.store.get("run", run["id"])

    def propose(self, run_id):
        run = self.store.get("run", run_id)
        if self.backend.kind == "sprites-experimental":
            if not self.claude:
                raise LGMError("Configure Claude to choose a cloud repair proposal")
            proposal = self.controller.verify_repair(run_id, self.claude.repair(run))
        else:
            proposals = self.controller.selective_repairs(run_id)
            if not proposals:
                raise LGMError(
                    "No selective repair can be derived from this run's journal"
                )
            proposal = self.controller.verify_repair(run_id, proposals[0])
        if proposal.get("status") == "verified":
            path = proposal.get("proposal", {}).get("path", "one file")
            proposal["night_alert"] = self.night_alert(
                (run.get("incident") or {}).get("id") or run_id,
                f"Night alert. I have a repair ready: restore {path}. It waits for your token.",
            )
        return proposal

    def decided(self, run_id, field, who, work):
        """Record who approved/declined before the controller acts; the audit listener reads it."""
        if who:
            run = self.store.get("run", run_id)
            run[field] = dict(who, at=now())
            self.controller.save(run)
        try:
            return work()
        except Exception:
            if who:
                run = self.store.get("run", run_id)
                run.pop(field, None)
                self.controller.save(run)
            raise

    def decline(self, run_id, reason, declined_by=None):
        result = self.decided(
            run_id,
            "declined_by",
            declined_by,
            lambda: self.controller.decline(run_id, reason),
        )
        self.refresh_case(run_id)
        return result

    def apply(self, run_id, proposal_id, approved_by=None):
        receipt = self.decided(
            run_id,
            "approved_by",
            approved_by,
            lambda: self.controller.apply(run_id, proposal_id),
        )
        try:
            self.publish_box(run_id)
        except Exception:
            pass  # the repair is applied either way; the "publish" operation retries the Box folder
        self.refresh_case(run_id)
        return receipt

    def publish_box(self, run_id):
        """Once per incident: readable Box folder, then the morning brief as a Box note and in voice."""
        try:
            self.prepare_ask(run_id)
        except LGMError:
            pass  # an unreadable note only delays the question; it never blocks the record
        run = self.store.get("run", run_id)
        record = run.get("incident")
        if (
            not isinstance(self.authority, BoxMemory)
            or run.get("memory_status") != "published"
            or run.get("box_folder")
        ):
            return None
        view = self.authority.publish_incident(record, run)
        run["box_folder"] = "published"
        run["box_evidence"] = self.evidence_pack(run, record)
        if self.semantic:
            # Without this a later night's semantic guard searches an empty namespace.
            try:
                self.index_incident(record["id"])
                run["pinecone_index"] = {"status": "indexed", "at": now()}
            except Exception as error:
                run["pinecone_index"] = {
                    "status": "failed",
                    "at": now(),
                    "error": str(error)[:200],
                }
        self.controller.save(run)
        run["delivery"] = personal.deliver(
            self.brief(run)["text"], self.delivery_backends(record, run)
        )
        self.controller.save(run)
        return view

    def delivery_backends(self, record, run):
        def box_note(text):
            folder = self.authority.incident_folder(record["id"], create=True)
            self.authority.write_into(
                folder, "morning-brief.txt", text.encode(), "text/plain"
            )

        def voice(text):
            briefing = morning_briefing(
                self.authority, self.speech, record, run, text=text[:900]
            )
            path = self.briefing_path(record["id"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(briefing["audio"])

        # Slack is not in the org's connector list yet; add "slack": fn here when it is.
        return {"box-note": box_note, **({"voice": voice} if self.speech else {})}

    # Personal agent: one owner, first person, every number from the journal.
    def ledger(self):
        return personal.ledger(self.store.list("run"))

    def brief(self, run):
        return personal.brief(run, self.ledger(), self.asked_once(run))

    @staticmethod
    def ask_key(path):
        return "ask-" + hashlib.sha256(path.encode()).hexdigest()[:24]

    def asked_once(self, run):
        """The run's open question, until the owner answers it."""
        asked = (run or {}).get("ask_once")
        if not asked:
            return None
        try:
            if self.store.get("ask", self.ask_key(asked["path"])).get("answer"):
                return None
        except LGMError:
            pass
        return asked

    def local_note(self):
        return self.root / BOUNDARIES_NOTE

    def note_text(self):
        if isinstance(self.authority, BoxMemory):
            return self.authority.note_text()
        path = self.local_note()
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def prepare_ask(self, run_id):
        """Decide once per run whether to ask; a path is asked about at most once, ever."""
        run = self.store.get("run", run_id)
        if "ask_once" in run or not run.get("incident"):
            return run.get("ask_once")
        text = self.note_text()
        path = personal.ask_path(
            run, boundaries.parse(text) if text is not None else None
        )
        asked = None
        if path:
            try:
                self.store.get(
                    "ask", self.ask_key(path)
                )  # asked on an earlier night: never again
            except LGMError:
                self.store.put(
                    "ask",
                    self.ask_key(path),
                    {"path": path, "run_id": run_id, "asked_at": now()},
                )
                asked = {"path": path, "question": personal.question(path)}
        run["ask_once"] = asked
        self.controller.save(run)
        return asked

    def answer_boundary(self, path, owner):
        """Write the owner's answer into the boundaries note (Box, else a local file)."""
        line = personal.note_line(path, owner)
        saved, box_file_id = "local", None
        if isinstance(self.authority, BoxMemory):
            try:
                entry = next(
                    (
                        e
                        for e in self.authority.items()
                        if e.get("type") == "file" and e.get("name") == BOUNDARIES_NOTE
                    ),
                    None,
                )
                text = self.authority.note_text([entry] if entry else [])
                body = (
                    (text if text is not None else boundaries.TEMPLATE).rstrip("\n")
                    + "\n"
                    + line
                    + "\n"
                )
                box_file_id = self.authority.save_file(
                    BOUNDARIES_NOTE, body.encode(), "text/plain", entry=entry
                )
                saved = "box"
            except LGMError:
                pass  # keep the answer locally; the store below still stops a second question
        if saved == "local":
            note = self.local_note()
            text = (
                note.read_text(encoding="utf-8")
                if note.is_file()
                else boundaries.TEMPLATE
            )
            note.parent.mkdir(parents=True, exist_ok=True)
            note.write_text(text.rstrip("\n") + "\n" + line + "\n", encoding="utf-8")
        key = self.ask_key(path)
        try:
            asked = self.store.get("ask", key)
        except LGMError:
            asked = {"path": path}
        self.store.put(
            "ask",
            key,
            dict(asked, answer=owner, line=line, answered_at=now(), saved_to=saved),
        )
        return {
            "path": path,
            "line": line,
            "saved_to": saved,
            "box_file_id": box_file_id,
        }

    def decide(self, run_id, choice):
        """The owner's answer to the brief: keep the repair, or undo it (restore the pre-repair checkpoint)."""
        if choice not in personal.DECISIONS:
            raise LGMError("Choose keep, undo or show")
        run = self.store.get("run", run_id)
        application = run.get("application") or {}
        if application.get("status") != "applied":
            raise LGMError("There is no applied repair to decide on")
        if choice == "show":
            return {"run_id": run_id, "show": self.view(run_id)}
        if (run.get("owner_decision") or {}).get("choice") == "undo":
            raise LGMError("The repair was already undone")
        if choice == "undo":
            with self.controller.workbench_lock(run_id):
                self.backend.restore(run["machine"], application["before_checkpoint"])
            run = self.store.get("run", run_id)
        run["owner_decision"] = {"choice": choice, "at": now()}
        self.controller.save(run)
        self.store.event(run_id, "owner_decision", run["owner_decision"])
        return run["owner_decision"]

    def briefing_path(self, incident_id):
        return self.root / "briefings" / (incident_id + ".mp3")

    def evidence_files(self, run):
        """Pre/post images of each file the applied repair changed, from the run's own material:
        after = the workbench now (checked against the verified manifest), before = after with the
        verified diff taken back out (checked against the night's final manifest)."""
        verification = (run.get("application") or {}).get("verification") or {}
        diff = verification.get("diff") or {}
        files = []
        for path in verification.get("changed_files") or []:
            item = {"path": path, "before": None, "after": None}
            blob = self.backend.read(run["machine"], path)
            if blob:
                item["after"] = base64.b64decode(blob["content"])
            expected = (verification.get("manifest") or {}).get(path)
            if (hashlib.sha256(item["after"]).hexdigest() if blob else None) != (
                expected or {}
            ).get("sha256"):
                item["note"] = "the workbench no longer matches the verified repair"
            night = (run.get("final_manifest") or {}).get(path)
            if night and not item.get("note"):
                try:
                    if diff.get("path") != path or diff.get("preview_truncated"):
                        raise ValueError("no full diff kept")
                    before = unpatch(
                        (item["after"] or b"").decode("utf-8"), diff["preview"]
                    ).encode()
                    if hashlib.sha256(before).hexdigest() != night["sha256"]:
                        raise ValueError("rebuilt file does not match")
                    item["before"] = before
                except (KeyError, UnicodeDecodeError, ValueError):
                    item["note"] = "the pre-repair copy could not be rebuilt"
            files.append(item)
        return files

    def evidence_pack(self, run, record):
        """before/after/repair.diff into the Box case folder. Best effort: never blocks the repair."""
        try:
            return self.authority.evidence_pack(record["id"], self.evidence_files(run))
        except Exception as error:
            return {"status": "failed", "error": type(error).__name__}

    def tonight_task(self, claim=False):
        """The owner's task from Box tonight/task.txt, or None. claim=True marks this
        (file id, etag) as run, so the same edit never starts a second night."""
        if not isinstance(self.authority, BoxMemory):
            raise LGMError("The Tonight inbox needs Box memory (LGM_BOX_FOLDER_ID)")
        path = self.root / "box-tonight-seen.json"
        seen = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
        task = self.authority.tonight_task({tuple(pair) for pair in seen})
        if task and claim:
            atomic_json(path, seen + [[task["file_id"], task["etag"]]])
        return task

    def write_task(self, text):
        """Operator route: write tonight/task.txt through the connector (labelled as such)."""
        if not isinstance(self.authority, BoxMemory):
            raise LGMError("The Tonight inbox needs Box memory (LGM_BOX_FOLDER_ID)")
        return self.authority.write_task(text)

    def task_from_box(self, run_id):
        """Hook for round scripts: claim tonight's Box task and label the run with its source."""
        task = self.tonight_task(claim=True)
        if task:
            run = self.store.get("run", run_id)
            run["task_source"] = task["task_source"]
            self.controller.save(run)
        return task

    def tonight_answer(self, run_id, date=None, stamp=None):
        """After the night: tonight/<date> answer.md (+ <date> briefing.mp3 if one was spoken).
        stamp (HH-MM) names one night of several on the same date: <date> <stamp> answer.md."""
        if not isinstance(self.authority, BoxMemory):
            raise LGMError("The Tonight inbox needs Box memory (LGM_BOX_FOLDER_ID)")
        run = self.store.get("run", run_id)
        date = date or datetime.now(IST).strftime("%Y-%m-%d")
        # A date and nothing else goes into the Box file name (ValueError otherwise).
        datetime.strptime(date, "%Y-%m-%d")
        if stamp is not None:
            datetime.strptime(stamp, "%H-%M")
            date = f"{date} {stamp}"
        text = tonight_answer_text(
            run, self.brief(run)["text"], self.settings.get("LGM_DESK_URL", DESK_URL)
        )
        self.authority.tonight_write(
            f"{date} answer.md", text.encode(), "text/markdown"
        )
        written = [f"{date} answer.md"]
        incident = (run.get("incident") or {}).get("id")
        mp3 = incident and self.briefing_path(incident)
        if mp3 and mp3.is_file():
            self.authority.tonight_write(
                f"{date} briefing.mp3", mp3.read_bytes(), "audio/mpeg"
            )
            written.append(f"{date} briefing.mp3")
        return {"written": written}

    def night_alert(self, incident_id, sentence):
        """One-sentence mp3 in the night-alarm voice, saved with the incident once (and in Box)."""
        if not self.speech:
            return None
        name = (
            "night-alert-" + hashlib.sha256(sentence.encode()).hexdigest()[:12] + ".mp3"
        )
        path = self.root / "alerts" / valid_id(incident_id) / name
        if path.is_file():
            return name
        try:
            audio = self.speech.speak_v2(sentence, "alarm")["body"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(audio)
            if isinstance(self.authority, BoxMemory) and incident_id.startswith(
                "incident-"
            ):
                folder = self.authority.incident_folder(incident_id, create=True)
                self.authority.write_into(folder, name, audio, "audio/mpeg")
        except (LGMError, OSError, KeyError):
            pass  # the alert is optional; the guard or proposal stands without it
        return name if path.is_file() else None

    def try_guard(self, command, run_id=None, alert=False):
        state = self.memory.refresh()
        runs = self.store.list("run")
        scope = (
            self.store.get("run", run_id).get("environment_id")
            if run_id
            else (runs[0].get("environment_id") if runs else None)
        )
        action = {"kind": "execute", "command": command}
        result = self.owner_note(
            action, assess(action, state["guards"], not state.get("stale", True), scope)
        )
        result = self.retrieval.review_action(
            result, {"kind": "execute", "command": command}, self.backend.kind
        )
        if alert and result["decision"] == "block":
            # Only the night run alerts; public guard checks never spend TTS.
            guard = next(g for g in state["guards"] if g["id"] in result["guard_ids"])
            result["night_alert"] = self.night_alert(
                guard["incident_id"],
                f"Night alert. I blocked {command}, because {guard['project']} still needs {guard['resource']}.",
            )
        self.log_block(command, result, state["guards"])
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
        decision = self.owner_note(
            action,
            assess(
                action,
                state["guards"],
                not state.get("stale", True),
                run.get("environment_id"),
            ),
        )
        receipt = {
            "started_at": now(),
            "action": action,
            "guard": decision,
            "executed": False,
            "memory": state["source"],
            "refreshed_at": state.get("last_success_at"),
        }
        self.log_block(action["command"], decision, state["guards"])
        # This demonstration never dispatches the command, including after disable.
        run["night_two"] = receipt
        self.controller.save(run)
        self.store.event(run_id, "fresh_session_guard", receipt)
        return receipt

    def owner_note(self, action, result):
        """The owner's boundaries note (Box, else the local file) can only tighten a decision: a path it calls "mine" is blocked."""
        if result["decision"] == "block":
            return result
        box = isinstance(self.authority, BoxMemory)
        try:
            paths = targets(action)
            if not paths:
                return result
            if box:
                facts = self.authority.note()
                note = boundaries.parse(facts["text"]) if facts else None
            else:
                text = self.note_text()
                note = boundaries.parse(text) if text is not None else None
        except (LGMError, OSError, ValueError):
            return result  # an unreadable note never loosens anything; stale guards already force review
        mine = (
            [
                j
                for j in (boundaries.judge(p, note) for p in paths)
                if j["verdict"] == "restore"
            ]
            if note
            else []
        )
        if not mine:
            return result
        where = " in Box" if box else ""
        return {
            "decision": "block",
            "reason": "; ".join(
                f"your boundaries note{where} says `{j['because']}` is yours"
                for j in mine
            ),
            "guard_ids": result.get("guard_ids", []),
            "boundaries": mine,
            # Box's own facts on the note version that decided this; local notes have none.
            **(
                {"owner_edit": facts["line"], "note_sha1": facts["sha1"]} if box else {}
            ),
        }

    def precedent(self, proposal, run_id=None):
        """Box search over past cases for the path a repair would touch (BoxMemory.precedent),
        quoted in the proposal. Without Box memory there is nothing to search."""
        if not isinstance(self.authority, BoxMemory):
            return None
        # A search must never stop a repair from being verified.
        try:
            return self.authority.precedent(
                (proposal or {}).get("path"), exclude=run_id
            )
        except Exception as error:
            return {
                "status": "failed",
                "line": f"past-incident search failed ({type(error).__name__})",
            }

    def note_facts(self):
        """The boundaries note's Box facts for a night's receipt (no text), or None."""
        if not isinstance(self.authority, BoxMemory):
            return None
        try:
            facts = self.authority.note()
        except (LGMError, OSError, ValueError) as error:
            return {
                "line": f"note unreadable ({type(error).__name__}): nothing loosened"
            }
        if not facts:
            return None
        return {
            k: facts[k]
            for k in (
                "sha1",
                "modified_by",
                "modified_at",
                "by_lgm",
                "template",
                "line",
            )
        } | {"rules": boundaries.summary(boundaries.parse(facts["text"]))}

    def publish_case(self, run_id, receipt):
        """An owner night's case folder in Box: incidents/<date HH-MM> <run>/ with answer.md,
        summary.md, briefing.mp3 (if one was spoken) and receipt.json. Re-publishing (after the
        owner's decision) rewrites the same folder, so the case file never goes stale."""
        if not isinstance(self.authority, BoxMemory):
            raise LGMError("Case files need Box memory (LGM_BOX_FOLDER_ID)")
        run = self.store.get("run", run_id)
        name = run.get("box_case") or (
            datetime.now(IST).strftime("%Y-%m-%d %H-%M ") + valid_id(run_id)
        )
        files = {
            "answer.md": (
                tonight_answer_text(
                    run,
                    self.brief(run)["text"],
                    self.settings.get("LGM_DESK_URL", DESK_URL),
                ).encode(),
                "text/markdown",
            ),
            "summary.md": (case_summary(receipt).encode(), "text/markdown"),
            "receipt.json": (
                scrubbed(json.dumps(receipt, indent=2)).encode(),
                "application/json",
            ),
        }
        incident = (run.get("incident") or {}).get("id")
        mp3 = incident and self.briefing_path(incident)
        if mp3 and mp3.is_file():
            files["briefing.mp3"] = (mp3.read_bytes(), "audio/mpeg")
        case = self.authority.publish_case(name, files)
        run = self.store.get("run", run_id)
        run.update(box_case=name, box_case_files=case)
        self.controller.save(run)
        return case

    def refresh_case(self, run_id):
        """After the owner decides a held owner night: its Box case file says so. Best effort."""
        run = self.store.get("run", run_id)
        if not run.get("box_case") or not isinstance(self.authority, BoxMemory):
            return None
        # The decision stands either way, so any failure here is reported, never raised.
        try:
            case = self.publish_case(run_id, night_receipt(self, run_id))
            # The desk's copy of the night's receipt (LGM_NIGHT_RECEIPTS) follows the decision too.
            folder = self.settings.get("LGM_NIGHT_RECEIPTS")
            if folder and (Path(folder) / f"{valid_id(run_id)}.json").is_file():
                write_receipt(self, run_id, folder)
            return case
        except Exception as error:
            return {"status": "failed", "error": type(error).__name__}

    def log_block(self, command, result, guards):
        if result["decision"] != "block" or not isinstance(self.authority, BoxMemory):
            return
        for guard in guards:
            if guard["id"] in result["guard_ids"]:
                self.authority.timeline(
                    guard["incident_id"], f"guard blocked {command}", result["reason"]
                )

    def reuse(self, run_id, incident_id):
        # Always fetch the current source, not the vector search payload/cache.
        return self.controller.reuse(run_id, self.authority.get(incident_id))

    def ask_memory(self, text):
        """Read-only "ask the memory": the 3 best past incidents for free text, each reread from
        Box (its bytes must match the sha1 Box holds) before it is shown. Never a repair."""
        # Every workbench's past nights, not only this desk's backend (the desk replays locally).
        result = self.retrieval.search(text, None, explain=False)
        verified = getattr(self.authority, "verified", {})
        top = []
        for hit in result["results"][:3]:
            why = hit["why_it_matched"]
            check = verified.get("lgm-" + hit["id"] + ".json")
            line = re.search(r"(?m)^Effect: (.+)$", hit["summary"])
            top.append(
                {
                    "incident": hit["id"],
                    "rank": why["rank"],
                    "score": round(hit["score"], 4),
                    "score_kind": why["score_kind"],
                    "summary": hit["summary"].split("\n")[0][:300],
                    "effect": line.group(1)[:200] if line else None,
                    "project": hit.get("project"),
                    "guard": why["box_recheck"]["guard_status"],
                    "box_check": (
                        {"source": "box", "sha1": check["sha1"], "sha1_ok": True}
                        | {"checked_at": check["checked_at"]}
                        if check
                        else {"source": self.authority.kind, "sha1_ok": None}
                    ),
                }
            )
        return {
            "query": text.strip()[:300],
            "memory": result["provider"],
            "mode": result["mode"],
            "note": result.get("note"),
            "results": top,
            "no_match": not top,
            "authorizes_repair": False,
        }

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
        seen = self.semantic.index(record)
        return {
            "indexed": incident_id,
            "visible": seen if isinstance(seen, dict) else None,
            "authorizes_repair": False,
        }

    def dismiss_review(self, incident_id):
        """The owner says a semantic review was a false alarm; Pinecone counts it on the incident."""
        if not hasattr(self.semantic, "dismissed"):
            raise LGMError("Connect the hybrid Pinecone index first")
        result = self.semantic.dismissed(valid_id(incident_id))
        if result is None:
            raise LGMError("Pinecone has no such incident")
        self.store.event(
            "integrations", "pinecone_dismissed", dict(result, incident_id=incident_id)
        )
        return dict(result, incident_id=incident_id, authorizes_repair=False)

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
                "workos": self.workos is not None,
            },
        }
