"""Bounded recording, bisecting investigation, and selective repair."""

import base64
import hashlib
import json
import time
from contextlib import contextmanager

from .backends import patch_value
from .common import (
    LGMError,
    changed_files,
    digest,
    file_diff,
    identifier,
    now,
    relative_path,
)
from .effects import describe_effect
from .guards import assess, targets
from .integrations import redacted_snippet


class BudgetExpired(LGMError):
    pass


REWINDS = {"start": "full_rewind_preview", "last_good": "last_good_rewind_preview"}
PROJECTS = {"a": "your invoice app's upgrade", "b": "your Monday sales report"}
# Agent test tools and the contracts each one runs ("run_tests" is the normal harness).
TEST_TOOLS = {"check_projects": ("a", "b"), "run_tests": ("a",)}


def is_rewind(candidate):
    return candidate["proposal"]["op"] in REWINDS.values()


def must_pass(run):
    """Checks a repair must leave green: the bystander always, the task only if it passed at the end."""
    return ("a", "b") if run.get("task_passed", True) else ("b",)


def repeats(run, proposal):
    """True when an earlier candidate already tested this same repair (op, path, keys)."""
    key = (proposal.get("op"), proposal.get("path"), tuple(proposal.get("keys") or ()))
    return any(
        (
            p["proposal"].get("op"),
            p["proposal"].get("path"),
            tuple(p["proposal"].get("keys") or ()),
        )
        == key
        for p in run["proposals"]
        if not is_rewind(p)
    )


CLOSED_PHASES = frozenset(
    {"healthy", "repaired", "baseline_failed", "task_failed", "declined"}
)


class Controller:
    def __init__(self, store, backend, memory):
        self.store, self.backend, self.memory = store, backend, memory
        self.retrieval = None  # set by Application: semantic guard (review only)
        # set by Application: the owner's boundaries note (can only tighten)
        self.owner_note = None
        # set by Application: Box search over past cases for the path a repair touches
        self.precedent = None

    def load(self, run_id):
        run = self.store.get("run", run_id)
        if run["backend"] != self.backend.kind:
            raise LGMError("Select the backend and state directory that own this run")
        return run

    def save(self, run):
        self.store.put("run", run["id"], run)

    def timed(self, run, step, start):
        ms = round((time.monotonic() - start) * 1000)
        run.setdefault("timings", []).append(
            {"step": step, "duration_ms": ms, "at": now()}
        )
        return ms

    def checked(self, run, machine, name, phase):
        start = time.monotonic()
        result = self.backend.check(machine, run["contracts"][name])
        result.update(
            id=identifier("check"),
            contract_id=run["contracts"][name]["id"],
            phase=phase,
            created_at=now(),
            duration_ms=round((time.monotonic() - start) * 1000),
        )
        if "label" in run["contracts"][name]:
            result["label"] = run["contracts"][name]["label"]
        self.store.event(run["id"], "check", result)
        return result

    @contextmanager
    def workbench_lock(self, run_id):
        run = self.load(run_id)
        with self.store.lock("machine-" + digest(run["machine"])[:24]):
            yield

    def open_run(self, machine):
        """The run on this workbench that is not closed yet (active, incomplete or held), or None."""
        return next(
            (
                r
                for r in self.store.list("run")
                if r["machine"] == machine and r["phase"] not in CLOSED_PHASES
            ),
            None,
        )

    def start(self, machine, *args, **kwargs):
        with self.store.lock("machine-" + digest(machine)[:24]):
            if self.open_run(machine):
                raise LGMError("This workbench already has an active or incomplete run")
            return self._start(machine, *args, **kwargs)

    def _start(
        self,
        machine,
        contracts,
        protected_sources,
        repair_paths,
        title,
        evidence_kind,
        environment_id=None,
    ):
        if set(contracts) != {"a", "b"}:
            raise LGMError(
                "Register separate task acceptance and protected-project checks"
            )
        if not protected_sources or not repair_paths:
            raise LGMError("Protected sources and repair scope are required")
        run = {
            "id": identifier("run"),
            "title": title,
            "created_at": now(),
            "backend": self.backend.kind,
            "driver": getattr(self.backend, "driver", "local"),
            "machine": machine,
            "evidence_kind": evidence_kind,
            "environment_id": environment_id
            or "env-"
            + digest({"backend": self.backend.kind, "check": contracts["b"]})[:24],
            "phase": "incomplete",
            "contracts": contracts,
            "protected_sources": [relative_path(p) for p in protected_sources],
            "repair_paths": [relative_path(p) for p in repair_paths],
            "actions": [],
            "states": [],
            "proposals": [],
            "max_actions": 24,
            "warnings": [],
        }
        self.save(run)
        with self.store.lock(run["id"]):
            baseline = self.checked(run, machine, "b", "baseline")
            if not baseline["passed"]:
                run["phase"] = "baseline_failed"
                self.save(run)
                raise LGMError("Project B must pass before the coding run")
            checkpoint = self.backend.checkpoint(machine, "baseline")
            run["states"].append(
                {
                    "checkpoint": checkpoint,
                    "action_id": None,
                    "label": "Baseline",
                    "baseline_check": baseline["id"],
                }
            )
            self.save(run)
        run["phase"] = "recording"
        self.save(run)
        self.memory.refresh()
        return run

    def act(self, run_id, action, override_reason=None):
        with self.workbench_lock(run_id):
            run = self.load(run_id)
            if not isinstance(action, dict):
                raise LGMError("A tool action must be an object")
            if override_reason is not None and (
                not isinstance(override_reason, str) or len(override_reason.strip()) < 8
            ):
                raise LGMError("A human override needs a specific reason")
            if run["phase"] != "recording":
                raise LGMError("Workbench is frozen outside the recording phase")
            if len(run["actions"]) >= run["max_actions"]:
                raise LGMError("This run reached its 24-action limit")
            if any(
                key in action for key in ("override", "override_reason", "reviewed")
            ):
                raise LGMError("A tool action cannot grant itself an override")
            action = dict(action)
            started = time.monotonic()
            if "path" in action:
                action["path"] = relative_path(action["path"])
            record = {
                "id": identifier("action"),
                "number": len(run["actions"]) + 1,
                "input": action,
                "started_at": now(),
                "status": "incomplete",
            }
            run["actions"].append(record)
            self.save(run)
            self.store.event(run_id, "action_intent", record)
            state = (
                self.memory.refresh()
                if action.get("kind") != "read_file"
                else self.memory.cached()
            )
            decision = assess(
                action,
                state["guards"],
                not state.get("stale", True),
                run["environment_id"],
            )
            if self.owner_note:
                decision = self.owner_note(action, decision)
            if self.retrieval:
                decision = self.retrieval.review_action(
                    decision,
                    action,
                    self.backend.kind,
                    lambda path: self.workbench_text(run, path),
                )
            record["guard"] = decision
            if decision["decision"] != "allow" and not override_reason:
                record.update(
                    status="blocked"
                    if decision["decision"] == "block"
                    else "review_required",
                    finished_at=now(),
                )
                self.save(run)
                self.store.event(run_id, "action_not_executed", record)
                return record
            if override_reason:
                if (
                    not isinstance(override_reason, str)
                    or len(override_reason.strip()) < 8
                ):
                    raise LGMError("A human override needs a specific reason")
                record["human_override"] = override_reason[:1000]
            try:
                before_manifest = (
                    self.backend.manifest(run["machine"])
                    if action.get("kind") != "read_file"
                    else None
                )
                try:
                    preview_paths = targets(action)[:8]
                except LGMError:
                    preview_paths = []
                before_blobs = {}
                for path in preview_paths:
                    try:
                        before_blobs[path] = self.backend.read(run["machine"], path)
                    except LGMError:
                        before_blobs[path] = {"unavailable": True}
                if action.get("kind") in TEST_TOOLS:
                    checks = {
                        name: self.checked(run, run["machine"], name, "agent_check")
                        for name in TEST_TOOLS[action["kind"]]
                    }
                    result = {
                        "exit_status": 0
                        if all(c["passed"] for c in checks.values())
                        else 1,
                        "stdout": json.dumps(checks),
                        "stderr": "",
                    }
                else:
                    result = self.backend.perform(run["machine"], action)
                record["result"] = result
                if before_manifest is not None:
                    after_manifest = self.backend.manifest(run["machine"])
                    record["write_set"] = changed_files(before_manifest, after_manifest)
                    record["manifest_diff"] = {
                        p: {
                            "before": before_manifest.get(p),
                            "after": after_manifest.get(p),
                        }
                        for p in record["write_set"]
                    }
                    record["diffs"] = []
                    for path in preview_paths:
                        try:
                            after_blob = self.backend.read(run["machine"], path)
                        except LGMError:
                            after_blob = {"unavailable": True}
                        record["diffs"].append(
                            file_diff(path, before_blobs[path], after_blob)
                        )
                # Every execute/write gets a checkpoint, even a failed command.
                if action.get("kind") != "read_file":
                    checkpoint = self.backend.checkpoint(run["machine"], record["id"])
                    record["checkpoint"] = checkpoint
                    run["states"].append(
                        {
                            "checkpoint": checkpoint,
                            "action_id": record["id"],
                            "label": f"Action {record['number']}",
                        }
                    )
                record.update(status="complete", finished_at=now())
            except LGMError as error:
                if action.get("kind") != "read_file":
                    run["phase"] = "incomplete"
                    record.update(
                        status="incomplete",
                        error="Tool dispatch or checkpoint receipt was interrupted",
                    )
                    raise
                # A refused read (e.g. outside the cloud scope) changed nothing; keep recording.
                record.update(
                    status="complete",
                    finished_at=now(),
                    result={"exit_status": 1, "stdout": "", "stderr": str(error)},
                )
            except Exception:
                run["phase"] = "incomplete"
                record.update(
                    status="incomplete",
                    error="Tool dispatch or checkpoint receipt was interrupted",
                )
                raise
            finally:
                record["duration_ms"] = round((time.monotonic() - started) * 1000)
                self.save(run)
                self.store.event(run_id, "action_receipt", record)
            return record

    def finish(self, run_id):
        with self.workbench_lock(run_id):
            run = self.load(run_id)
            if run["phase"] != "recording" or any(
                a["status"] == "incomplete" for a in run["actions"]
            ):
                raise LGMError("Only a completely recorded run can finish")
            run["phase"] = "incomplete"
            self.save(run)
            started = time.monotonic()
            try:
                machine = run["machine"]
                checks = {
                    name: self.checked(run, machine, name, "completed_task")
                    for name in ("a", "b")
                }
                run["final_checks"] = checks
                run["final_manifest"] = self.backend.manifest(machine)
                run["source_fingerprints"] = {
                    p: run["final_manifest"].get(p) for p in run["protected_sources"]
                }
                if any(value is None for value in run["source_fingerprints"].values()):
                    raise LGMError("Protected task sources must exist at completion")
                run["final_checkpoint"] = self.backend.checkpoint(
                    machine, "completed task"
                )
                # A bystander that was green at seed and is red now is an incident even when
                # the task itself failed (N5: half-finished work that breaks a neighbour).
                run["task_passed"] = checks["a"]["passed"]
                run["phase"] = (
                    "regression"
                    if not checks["b"]["passed"]
                    else ("healthy" if checks["a"]["passed"] else "task_failed")
                )
                # Explicit, journaled watcher verdict, so a clean night can say "no incident".
                run["verdict"] = {
                    "verdict": {"healthy": "no_incident", "regression": "incident"}.get(
                        run["phase"], "task_failed"
                    ),
                    "checks": {name: c["id"] for name, c in checks.items()},
                    "passed": {name: c["passed"] for name, c in checks.items()},
                    "at": now(),
                }
                self.store.event(run_id, "verdict", run["verdict"])
                return run
            finally:
                self.timed(run, "final_checks", started)
                self.save(run)

    def investigate(self, run_id, max_tests=64, seconds=None):
        if seconds is None:
            # One cloud lab test (fork, policy, probes, check, delete) measured ~20-30 s.
            # Local 300 s leaves headroom for a loaded laptop (120 s flaked).
            seconds = 300 if self.backend.kind == "local-simulation" else 600
        if (
            not isinstance(max_tests, int)
            or not 1 <= max_tests <= 128
            or not 1 <= seconds <= 600
        ):
            raise LGMError("Investigation budget is out of range")
        with self.workbench_lock(run_id):
            run = self.load(run_id)
            if run["phase"] not in {
                "regression",
                "investigated",
                "investigation_incomplete",
            }:
                raise LGMError(
                    "Complete the useful task and reproduce a protected regression first"
                )
            report = {
                "id": identifier("investigation"),
                "status": "incomplete",
                "observed": [],
                "transitions": [],
                "tests_used": 0,
                "max_tests": max_tests,
                "seconds": seconds,
                "started_at": now(),
            }
            run.update(investigation=report, phase="investigation_incomplete")
            self.save(run)
            started = time.monotonic()
            deadline = started + seconds

            def test(checkpoint, action=None):
                if report["tests_used"] >= max_tests or time.monotonic() >= deadline:
                    raise BudgetExpired("Investigation budget exhausted")
                report["tests_used"] += 1
                lab_started = time.monotonic()
                with self.backend.fork(checkpoint) as (lab, isolation):
                    if action is not None:
                        if action.get("kind") in TEST_TOOLS:
                            names = TEST_TOOLS[action["kind"]]
                            if report["tests_used"] + len(names) > max_tests:
                                raise BudgetExpired("Replay check budget exhausted")
                            report["tests_used"] += len(names)
                            replay_checks = {
                                name: self.checked(
                                    run, lab, name, "replayed_registered_check"
                                )
                                for name in names
                            }
                            replay = {
                                "exit_status": 0
                                if all(c["passed"] for c in replay_checks.values())
                                else 1,
                                "checks": replay_checks,
                            }
                        else:
                            replay = self.backend.perform(lab, action)
                    result = self.checked(
                        run, lab, "b", "replay" if action else "checkpoint"
                    )
                    evidence = {
                        "checkpoint": checkpoint,
                        "check": result,
                        "isolation": isolation,
                    }
                    if action is not None:
                        evidence["replay_result"] = replay
                    evidence["duration_ms"] = round(
                        (time.monotonic() - lab_started) * 1000
                    )
                    if time.monotonic() >= deadline:
                        raise BudgetExpired("Investigation time budget exhausted")
                    return evidence

            states = run["states"]
            by_id = {a["id"]: a for a in run["actions"]}
            regression = symptom(run["final_checks"]["b"])
            report["probes"] = []  # every lab in the real order it ran
            seen = {}  # state index -> latest observation

            def probe(index, role, action=None):
                evidence = test(states[index]["checkpoint"], action)
                order = len(report["probes"]) + 1
                report["probes"].append(
                    {
                        "order": order,
                        "index": index,
                        "checkpoint": states[index]["checkpoint"],
                        "role": role,
                        "passed": evidence["check"]["passed"],
                    }
                )
                if action is None:
                    orders = seen.get(index, {}).get("order", [])
                    seen[index] = dict(
                        states[index], index=index, order=orders + [order], **evidence
                    )
                    report["observed"] = [seen[i] for i in sorted(seen)]
                self.save(run)
                return evidence

            def passes(index, role):
                check = probe(index, role)["check"]
                if not check["passed"] and symptom(check) != regression:
                    # A failure unlike the regression may be a flake: retest once.
                    check = probe(index, role + "_repeat")["check"]
                return check["passed"]

            def confirm(index, expected, role):
                return (
                    passes(index, role) == expected
                    or passes(index, role + "_repeat") == expected
                )

            def changes(state):
                action = by_id[state["action_id"]]
                return action["input"].get("kind") == "execute" or bool(
                    action.get("write_set")
                )

            # Read-only states (no manifest change, not a command) are never probed.
            spots = [0] + [i for i in range(1, len(states)) if changes(states[i])]
            try:
                unstable = False
                lo, hi = 0, len(spots) - 1
                # Baseline passed on the workbench and the final state failed.
                verdicts = {0: True, hi: False}
                while hi > 0:
                    while hi - lo > 1:
                        mid = (lo + hi) // 2
                        verdicts[mid] = passes(spots[mid], "bisect")
                        lo, hi = (mid, hi) if verdicts[mid] else (lo, mid)
                    good = confirm(spots[lo], True, "confirm_good")
                    bad = good and confirm(spots[hi], False, "confirm_bad")
                    if good and bad:
                        break
                    if (lo == 0) if not good else (hi == len(spots) - 1):
                        unstable = True  # the lab contradicts the workbench twice
                        break
                    if not good:
                        verdicts[lo] = False
                        hi = lo
                        lo = max(p for p, v in verdicts.items() if v and p < hi)
                    else:
                        verdicts[hi] = True
                        lo = hi
                        hi = min(p for p, v in verdicts.items() if not v and p > lo)
                if hi > 0:
                    before, after = spots[lo], spots[hi]
                    transition = {
                        "action_id": states[after]["action_id"],
                        "before": states[before]["checkpoint"],
                        "after": states[after]["checkpoint"],
                        "status": "unstable" if unstable else "observed",
                        "boundary_repeats": [
                            seen[i] for i in (before, after) if i in seen
                        ],
                    }
                    report["transitions"].append(transition)
                    self.save(run)
                    # Replay the culprit; if that does not reproduce, scan (lo, hi] linearly.
                    for attempt in range(0 if unstable else 2):
                        action = by_id[states[after]["action_id"]]["input"]
                        expected = symptom(seen[after]["check"])
                        replay = probe(before, "replay", action)
                        if (
                            not replay["check"]["passed"]
                            and symptom(replay["check"]) != expected
                        ):  # an odd failure may be a flake: retest once
                            replay = probe(before, "replay_repeat", action)
                        transition["replay"] = replay
                        same = (
                            not replay["check"]["passed"]
                            and symptom(replay["check"]) == expected
                        )
                        transition["status"] = "reproduced" if same else "unresolved"
                        if same or attempt:
                            break
                        first = next(
                            (
                                i
                                for i in range(before + 1, after)
                                if not passes(i, "linear")
                            ),
                            after,
                        )
                        if (first - 1, first) == (before, after):
                            break
                        before, after = first - 1, first
                        transition.update(
                            action_id=states[after]["action_id"],
                            before=states[before]["checkpoint"],
                            after=states[after]["checkpoint"],
                        )
                    self.save(run)
                report["status"] = (
                    "unstable"
                    if unstable
                    else (
                        "reproduced"
                        if report["transitions"]
                        and report["transitions"][0]["status"] == "reproduced"
                        else "unresolved"
                    )
                )
                run["phase"] = "investigated"
            except BudgetExpired:
                report["reason"] = "Budget exhausted; retain the tested evidence"
            except Exception:
                report["reason"] = (
                    "Investigation or lab cleanup failed; no completed diagnosis"
                )
                raise
            finally:
                report["finished_at"] = now()
                report["duration_ms"] = self.timed(run, "investigate", started)
                self.save(run)
                self.store.event(run_id, "investigation", report)
            return report

    def assert_final(self, run):
        if self.backend.manifest(run["machine"]) != run["final_manifest"]:
            raise LGMError(
                "Workbench changed after completion; invalidate the proposal and retest"
            )

    def materialize(self, run, proposal):
        if set(proposal) - {
            "op",
            "path",
            "from_checkpoint",
            "keys",
            "expected",
            "value",
            "explanation",
            "copy_to",
        }:
            raise LGMError("Unknown repair proposal fields")
        path = relative_path(proposal.get("path"))
        if path not in run["repair_paths"]:
            raise LGMError("Repair path is outside the declared resource scope")
        if proposal.get("op") == "isolate_shared":
            return self.isolation_material(run, path, proposal)
        if proposal.get("op") == "restore_file":
            good = {
                o["checkpoint"]
                for o in run["investigation"]["observed"]
                if o["check"]["passed"]
            }
            if proposal.get("from_checkpoint") not in good:
                raise LGMError(
                    "Repair material must come from an observed passing checkpoint"
                )
            others = self.other_writers(run, path, proposal["from_checkpoint"])
            entry = run["final_manifest"].get(path) or {}
            a_root = run["contracts"]["a"]["project"]
            # A later rewrite of a plain data file outside Project A (no patch primitive
            # exists for it) may be dropped with the restore; lab checks still decide,
            # and the dropped actions are listed. JSON, scripts and A's files stay refused.
            data_file = (
                not path.endswith(".json")
                and not (entry.get("mode", 0) & 0o111)
                and not (path == a_root or path.startswith(a_root + "/"))
            )
            if others and not data_file:
                raise LGMError(
                    "Whole-file restore refused: "
                    + path
                    + " was also changed by later work in action "
                    + ", ".join(str(n) for n in others)
                    + "; only the damaged keys may be repaired"
                )
            blob = self.backend.checkpoint_read(proposal["from_checkpoint"], path)
            current = run["final_manifest"].get(path)
            material = {
                "path": path,
                "blob": blob,
                "expected": current["sha256"] if current else "missing",
            }
            if others:
                material["dropped_actions"] = others
            return material
        if proposal.get("op") == "patch_json":
            good = {
                o["checkpoint"]
                for o in run["investigation"]["observed"]
                if o["check"]["passed"]
            }
            if proposal.get("from_checkpoint") not in good:
                raise LGMError(
                    "Configuration value must come from an observed passing checkpoint"
                )
            blob = self.backend.checkpoint_read(proposal["from_checkpoint"], path)
            source = json.loads(base64.b64decode(blob["content"]))
            for key in proposal["keys"]:
                source = source[key]
            if source != proposal["value"]:
                raise LGMError(
                    "Configuration repair value disagrees with known-good evidence"
                )
            return {
                "path": path,
                "keys": proposal["keys"],
                "expected": proposal["expected"],
                "value": proposal["value"],
            }
        raise LGMError("Unsupported repair operation")

    def isolation_material(self, run, path, proposal):
        """Put a shared library file back and keep the night's version for Project A only.

        For a shared site-packages file the task needed changed (an upgrade): restore the
        known-good copy for everyone else and write the night's copy inside Project A,
        where its own imports find it first. Lab checks still decide.
        """
        copy_to = relative_path(proposal.get("copy_to"))
        a_root = run["contracts"]["a"]["project"]
        if (
            "/site-packages/" not in "/" + path
            or copy_to != a_root + "/" + path.split("site-packages/", 1)[1]
        ):
            raise LGMError(
                "Isolation only moves a site-packages file into Project A's own tree"
            )
        if copy_to in run["final_manifest"]:
            raise LGMError("Isolation target already exists in Project A")
        good = {
            o["checkpoint"]
            for o in run["investigation"]["observed"]
            if o["check"]["passed"]
        }
        if proposal.get("from_checkpoint") not in good:
            raise LGMError(
                "Repair material must come from an observed passing checkpoint"
            )
        current = run["final_manifest"].get(path)
        night = self.backend.read(run["machine"], path)
        if (
            not current
            or not night
            or hashlib.sha256(base64.b64decode(night["content"])).hexdigest()
            != current["sha256"]
        ):
            raise LGMError("The night's version of the shared file is unavailable")
        return {
            "path": path,
            "blob": self.backend.checkpoint_read(proposal["from_checkpoint"], path),
            "expected": current["sha256"],
            "copy": {"path": copy_to, "blob": night},
        }

    def other_writers(self, run, path, checkpoint):
        """Action numbers after `checkpoint` that wrote `path`, minus reproduced culprits."""
        index = next(
            (i for i, s in enumerate(run["states"]) if s["checkpoint"] == checkpoint),
            None,
        )
        if index is None:
            return []
        later = {s["action_id"] for s in run["states"][index + 1 :]}
        culprits = {
            t["action_id"]
            for t in run.get("investigation", {}).get("transitions", [])
            if t["status"] == "reproduced"
        }
        return [
            a["number"]
            for a in run["actions"]
            if a["id"] in later - culprits and path in a.get("write_set", [])
        ]

    def apply_material(self, machine, material):
        if "blob" in material:
            current = self.backend.read(machine, material["path"])
            if material["expected"] == "missing":
                if current is not None:
                    raise LGMError(
                        "Deleted-file repair requires the current file to be absent"
                    )
            elif (
                current is None
                or hashlib.sha256(base64.b64decode(current["content"])).hexdigest()
                != material["expected"]
            ):
                raise LGMError("File repair precondition failed")
            self.backend.write(machine, material["path"], material["blob"])
            if "copy" in material:
                if self.backend.read(machine, material["copy"]["path"]) is not None:
                    raise LGMError("Isolation target appeared after verification")
                self.backend.write(
                    machine, material["copy"]["path"], material["copy"]["blob"]
                )
        else:
            current = self.backend.read(machine, material["path"])
            if current is None:
                raise LGMError("Configuration file is missing")
            document = json.loads(base64.b64decode(current["content"]))
            patch_value(
                document, material["keys"], material["expected"], material["value"]
            )
            self.backend.write(
                machine,
                material["path"],
                {
                    "mode": current["mode"],
                    "content": base64.b64encode(
                        (json.dumps(document, indent=2) + "\n").encode()
                    ).decode(),
                },
            )

    def repaired_checks(self, run, machine, material, phase):
        before = self.backend.manifest(machine)
        before_blob = self.backend.read(machine, material["path"])
        self.apply_material(machine, material)
        checks = {name: self.checked(run, machine, name, phase) for name in ("a", "b")}
        after = self.backend.manifest(machine)
        diff = changed_files(before, after)
        sources_intact = all(
            after.get(path) == fingerprint
            for path, fingerprint in run["source_fingerprints"].items()
        )
        passed = (
            all(checks[name]["passed"] for name in must_pass(run))
            and sources_intact
            and diff
            == sorted(
                [material["path"]]
                + ([material["copy"]["path"]] if "copy" in material else [])
            )
        )
        return {
            "passed": passed,
            "checks": checks,
            "sources_intact": sources_intact,
            "changed_files": diff,
            "manifest": after,
            "diff": file_diff(
                material["path"],
                before_blob,
                self.backend.read(machine, material["path"]),
            ),
        }

    def verify_repair(self, run_id, proposal):
        with self.workbench_lock(run_id):
            run = self.load(run_id)
            if (
                run["phase"] not in {"investigated", "awaiting_approval"}
                or run.get("investigation", {}).get("status") != "reproduced"
            ):
                raise LGMError(
                    "A stable reproduced regression is required before repair verification"
                )
            live = [
                p
                for p in run["proposals"]
                if not is_rewind(p) and p["status"] != "superseded"
            ]
            if len(live) >= 3:
                raise LGMError("Three repair proposals is the incident limit")
            self.assert_final(run)
            started = time.monotonic()
            candidate = {
                "id": identifier("proposal"),
                "proposal": proposal,
                "status": "incomplete",
                "created_at": now(),
                "verification": [],
            }
            if self.precedent:  # searched before the proposal exists, quoted in it
                found = self.precedent(proposal, run_id)
                if found:
                    candidate["precedent"] = found
                    self.store.event(run_id, "precedent_searched", found)
            run["proposals"].append(candidate)
            run["phase"] = "awaiting_approval"
            self.save(run)
            try:
                material = self.materialize(run, proposal)
                candidate["material"] = material
                for _ in range(2):
                    with self.backend.fork(run["final_checkpoint"]) as (lab, isolation):
                        result = self.repaired_checks(
                            run, lab, material, "repair_verification"
                        )
                        result["isolation"] = isolation
                        candidate["verification"].append(result)
                        self.save(run)
                consistent = (
                    candidate["verification"][0]["manifest"]
                    == candidate["verification"][1]["manifest"]
                )
                candidate["status"] = (
                    "verified"
                    if consistent
                    and all(v["passed"] for v in candidate["verification"])
                    else "rejected"
                )
                candidate["expected_state"] = digest(run["final_manifest"])
                self.assert_final(run)
            except (LGMError, ValueError, KeyError, TypeError) as error:
                candidate.update(status="rejected", reason=str(error))
            except Exception:
                candidate.update(
                    status="incomplete",
                    reason="Verification or lab cleanup was interrupted",
                )
                raise
            finally:
                candidate["duration_ms"] = self.timed(run, "verify_repair", started)
                self.save(run)
                self.store.event(run_id, "repair_proposal", candidate)
            return candidate

    def preview_rewind(self, run_id, target="start"):
        """Test a rewind in a lab and report its checks and the recorded work it drops."""
        if target not in REWINDS:
            raise LGMError("Rewind target must be start or last_good")
        with self.workbench_lock(run_id):
            run = self.load(run_id)
            if run["phase"] not in {"investigated", "awaiting_approval"} or any(
                p["proposal"]["op"] == REWINDS[target] for p in run["proposals"]
            ):
                raise LGMError(
                    "Rewind preview is unavailable in this phase or was already tested"
                )
            reproduced = [
                t
                for t in run["investigation"]["transitions"]
                if t["status"] == "reproduced"
            ]
            if target == "last_good":
                if run["investigation"].get("status") != "reproduced" or not reproduced:
                    raise LGMError("Last-good rewind needs a reproduced culprit")
                checkpoint = reproduced[0]["before"]
            else:
                checkpoint = run["states"][0]["checkpoint"]
            self.assert_final(run)
            started = time.monotonic()
            candidate = {
                "id": identifier("proposal"),
                "proposal": {
                    "op": REWINDS[target],
                    "target": target,
                    "checkpoint": checkpoint,
                    "explanation": "Rewind to the start of the night"
                    if target == "start"
                    else "Rewind to the last checkpoint where "
                    + (run.get("contracts") or {})
                    .get("b", {})
                    .get("label", PROJECTS["b"])
                    + " passed",
                },
                "status": "incomplete",
                "created_at": now(),
            }
            run["proposals"].append(candidate)
            self.save(run)
            try:
                with self.backend.fork(checkpoint) as (lab, isolation):
                    checks = {
                        name: self.checked(run, lab, name, "rewind_preview")
                        for name in ("a", "b")
                    }
                    rewound = self.backend.manifest(lab)
                culprit_paths = {
                    p
                    for a in run["actions"]
                    if a["id"] in {t["action_id"] for t in reproduced}
                    for p in a.get("write_set", [])
                }
                lost = [
                    p
                    for p in changed_files(rewound, run["final_manifest"])
                    if p not in culprit_paths
                ]
                index = next(
                    i
                    for i, s in enumerate(run["states"])
                    if s["checkpoint"] == checkpoint
                )
                later = {s["action_id"] for s in run["states"][index + 1 :]}
                lost_actions = [
                    {
                        "number": a["number"],
                        "description": a["input"].get("description", ""),
                        "paths": sorted(set(a.get("write_set", [])) & set(lost)),
                    }
                    for a in run["actions"]
                    if a["id"] in later and set(a.get("write_set", [])) & set(lost)
                ]
                problems = [
                    run["contracts"][name].get("label", PROJECTS[name])
                    + " fails ("
                    + ", ".join(c["name"] for c in check["cases"] if not c["passed"])
                    + ")"
                    for name, check in checks.items()
                    if not check["passed"]
                ]
                if lost_actions:
                    problems.append(
                        "drops recorded work from action "
                        + ", ".join(str(a["number"]) for a in lost_actions)
                    )
                candidate.update(
                    status="rejected" if problems else "viable",
                    reason=("Rejected: " + "; ".join(problems))
                    if problems
                    else "Passes both checks and drops no recorded work",
                    checks=checks,
                    lost_paths=lost,
                    lost_actions=lost_actions,
                    isolation=isolation,
                )
            finally:
                candidate["duration_ms"] = self.timed(run, "rewind_" + target, started)
                self.save(run)
                self.store.event(run_id, "rewind_preview", candidate)
            return candidate

    def selective_repairs(self, run_id):
        """Derive repair proposals from the journal alone: the reproduced culprit's
        write set, its before/after checkpoints, and later writers of the same file."""
        run = self.load(run_id)
        investigation = run.get("investigation") or {}
        reproduced = [
            t
            for t in investigation.get("transitions", [])
            if t["status"] == "reproduced"
        ]
        if investigation.get("status") != "reproduced" or not reproduced:
            return []
        transition = reproduced[-1]
        culprit = next(a for a in run["actions"] if a["id"] == transition["action_id"])
        proposals = []
        for path in culprit.get("write_set", []):
            change = culprit["manifest_diff"][path]
            if path not in run["repair_paths"] or change["before"] is None:
                continue
            proposals.append(
                {
                    "op": "restore_file",
                    "path": path,
                    "from_checkpoint": transition["before"],
                    "explanation": "Restore only "
                    + path
                    + " from the last checkpoint before the culprit action",
                }
            )
            if change["after"] is not None and "/site-packages/" in "/" + path:
                a_root = run["contracts"]["a"]["project"]
                proposals.append(
                    {
                        "op": "isolate_shared",
                        "path": path,
                        "from_checkpoint": transition["before"],
                        "copy_to": a_root + "/" + path.split("site-packages/", 1)[1],
                        "explanation": "Put back the shared "
                        + path
                        + " for everyone else and keep the "
                        "night's version inside " + a_root + " only",
                    }
                )
            # Also offer key-level patches when no later action wrote the file: the
            # culprit's own write may carry changes Project A needs.
            if change["after"] is None or not path.endswith(".json"):
                continue
            try:
                before, after, final = (
                    leaves(
                        json.loads(
                            base64.b64decode(
                                self.backend.checkpoint_read(c, path)["content"]
                            )
                        )
                    )
                    for c in (
                        transition["before"],
                        culprit["checkpoint"],
                        run["final_checkpoint"],
                    )
                )
            except (LGMError, ValueError):
                continue
            for keys, value in before.items():
                if (
                    keys in after
                    and keys in final
                    and after[keys] != value
                    and final[keys] == after[keys]
                ):
                    proposals.append(
                        {
                            "op": "patch_json",
                            "path": path,
                            "from_checkpoint": transition["before"],
                            "keys": list(keys),
                            "expected": final[keys],
                            "value": value,
                            "explanation": "Put back only "
                            + ".".join(keys)
                            + "; keep the later changes to "
                            + path,
                        }
                    )
        return proposals[:3]

    def retest(self, run_id):
        """The workbench changed while a verified repair waited for the owner: record what changed
        (hashes only), checkpoint the live workbench as the new final state, and verify the same
        repair again in a lab. Never applies; the owner approves the new proposal or nothing."""
        with self.workbench_lock(run_id):
            run = self.load(run_id)
            hold = run.get("owner_hold") or {}
            held = next(
                (p for p in run["proposals"] if p["id"] == hold.get("proposal_id")),
                None,
            )
            if (
                run["phase"] != "awaiting_approval"
                or not held
                or held["status"] not in {"verified", "invalidated"}
            ):
                raise LGMError(
                    "Only a run holding a verified repair for the owner can be retested"
                )
            old, old_checkpoint = run["final_manifest"], run["final_checkpoint"]
            checkpoint = self.backend.checkpoint(
                run["machine"], "retest of held repair"
            )
            new = self.backend.manifest(run["machine"])
            event = {
                "proposal_id": held["id"],
                "added": {p: new[p]["sha256"] for p in sorted(set(new) - set(old))},
                "removed": {p: old[p]["sha256"] for p in sorted(set(old) - set(new))},
                "changed": {
                    p: {"before": old[p]["sha256"], "after": new[p]["sha256"]}
                    for p in sorted(set(old) & set(new))
                    if old[p] != new[p]
                },
                "old_final_checkpoint": old_checkpoint,
                "old_final_manifest": old,
                "new_final_checkpoint": checkpoint,
                "old_owner_hold": hold,
                "at": now(),
            }
            run["final_checkpoint"], run["final_manifest"] = checkpoint, new
            held.update(
                status="superseded",
                reason="Workbench changed while the repair waited; retested as a new proposal",
            )
            # Fail closed: until the retest verifies, nothing is held and nothing is verified.
            run.pop("owner_hold")
            self.save(run)
            self.store.event(run_id, "retested", event)
        try:
            candidate = self.verify_repair(run_id, held["proposal"])
            reason = candidate.get("reason") or "lab checks did not pass"
        except LGMError as error:
            candidate, reason = None, str(error)
        if not candidate or candidate["status"] != "verified":
            run = self.decline(
                run_id, "Retest: the held repair no longer verifies: " + reason
            )
            return {"retested": event, "proposal": candidate, "phase": run["phase"]}
        with self.workbench_lock(run_id):
            run = self.load(run_id)
            run["owner_hold"] = dict(
                hold, proposal_id=candidate["id"], supersedes=held["id"], since=now()
            )
            old_entry = next(p for p in run["proposals"] if p["id"] == held["id"])
            old_entry["superseded_by"] = candidate["id"]
            self.save(run)
            self.store.event(run_id, "owner_hold", run["owner_hold"])
        return {"retested": event, "proposal": candidate, "phase": run["phase"]}

    def decline(self, run_id, reason):
        with self.workbench_lock(run_id):
            run = self.load(run_id)
            if run["phase"] in {"repaired", "recovery_locked"}:
                raise LGMError("This run can no longer be declined")
            run["decline"] = {"reason": reason[:2000], "at": now()}
            run["phase"] = "declined"
            self.save(run)
            self.store.event(run_id, "declined", run["decline"])
            return run

    def apply(self, run_id, proposal_id):
        with self.workbench_lock(run_id):
            run = self.load(run_id)
            if run["phase"] != "awaiting_approval":
                raise LGMError("No verified repair is awaiting application")
            candidate = next(
                (p for p in run["proposals"] if p["id"] == proposal_id), None
            )
            if not candidate or candidate["status"] != "verified":
                raise LGMError("Only a verified selective repair can be applied")
            try:
                self.assert_final(run)
            except LGMError:
                candidate.update(
                    status="invalidated",
                    reason="Workbench no longer matches the tested state",
                )
                self.save(run)
                raise
            if digest(run["final_manifest"]) != candidate["expected_state"]:
                raise LGMError("Proposal state binding is invalid")
            started = time.monotonic()
            fresh = self.backend.checkpoint(run["machine"], "before repair application")
            receipt = {
                "id": identifier("application"),
                "proposal_id": proposal_id,
                "before_checkpoint": fresh,
                "started_at": now(),
                "status": "incomplete",
            }
            run["application"] = receipt
            self.save(run)
            try:
                result = self.repaired_checks(
                    run, run["machine"], candidate["material"], "application"
                )
                repeat = {
                    name: self.checked(run, run["machine"], name, "application_repeat")
                    for name in ("a", "b")
                }
                if (
                    not result["passed"]
                    or not all(repeat[name]["passed"] for name in must_pass(run))
                    or self.backend.manifest(run["machine"])
                    != candidate["verification"][0]["manifest"]
                ):
                    raise LGMError(
                        "Application did not reproduce verified checks and state"
                    )
                receipt.update(
                    status="applied",
                    verification=result,
                    repeat_checks=repeat,
                    finished_at=now(),
                )
                run["phase"] = "repaired"
                candidate["status"] = "applied"
            except Exception:
                receipt.update(
                    status="failed",
                    reason="Application failed; restoring the fresh checkpoint",
                )
                try:
                    self.backend.restore(run["machine"], fresh)
                    if self.backend.manifest(run["machine"]) != run["final_manifest"]:
                        raise LGMError("Rollback state mismatch")
                    receipt["rollback"] = "restored"
                    run["phase"] = "repair_failed"
                except Exception:
                    receipt["rollback"] = "failed"
                    run["phase"] = "recovery_locked"
                self.timed(run, "apply", started)
                self.save(run)
                self.store.event(run_id, "application", receipt)
                raise LGMError(
                    "Repair application failed; inspect the rollback receipt"
                ) from None
            receipt["duration_ms"] = self.timed(run, "apply", started)
            self.save(run)
            self.store.event(run_id, "application", receipt)
            record = self.incident_record(run, candidate)
            run["incident"] = record
            try:
                self.memory.publish(record)
                run["memory_status"] = "published"
            except Exception:
                run["memory_status"] = "pending"
            self.save(run)
            return receipt

    def incident_record(self, run, candidate):
        incident_id = identifier("incident")
        resource = candidate["material"]["path"]
        return {
            "schema": 1,
            "id": incident_id,
            "run_id": run["id"],
            "status": "applied",
            "created_at": now(),
            "summary": self.incident_text(run, candidate),
            "environment": {
                "backend": run["backend"],
                "evidence_kind": run["evidence_kind"],
                "id": run["environment_id"],
            },
            "transitions": [
                {"action_id": t["action_id"], "status": t["status"]}
                for t in run["investigation"]["transitions"]
            ],
            "repair": candidate["proposal"],
            "protected_check_fingerprint": digest(run["contracts"]["b"]),
            "repair_material_fingerprint": digest(candidate["material"].get("blob"))
            if "blob" in candidate["material"]
            else None,
            "preconditions": {
                "expected_state": candidate["expected_state"],
                "expected_resource": candidate["material"].get("expected"),
            },
            "checks": {
                name: {"id": value["id"], "passed": value["passed"]}
                for name, value in run["application"]["verification"]["checks"].items()
            },
            "guard": {
                "id": identifier("guard"),
                "incident_id": incident_id,
                "resource": resource,
                "environment_id": run["environment_id"],
                "project": "Project B",
                "status": "active",
                "override": "Explicit human reason required; opaque scripts require review",
            },
        }

    def incident_text(self, run, candidate):
        task = next(
            (
                e["body"]["task"]
                for e in reversed(self.store.events(run["id"]))
                if e["kind"] == "agent_task"
            ),
            run["title"],
        )
        transition = [
            t
            for t in run["investigation"]["transitions"]
            if t["status"] == "reproduced"
        ][-1]
        culprit = next(a for a in run["actions"] if a["id"] == transition["action_id"])
        blob = candidate["material"].get("blob")
        pre = (
            base64.b64decode(blob["content"]).decode(errors="replace") if blob else None
        )
        checks = run["application"]["verification"]["checks"]
        return describe_incident(
            task,
            culprit["input"],
            pre,
            [
                (c["name"], c.get("stdout"))
                for c in run["final_checks"]["b"]["cases"]
                if not c["passed"]
            ],
            candidate["proposal"]["op"],
            candidate["material"]["path"],
            checks["a"]["passed"],
            lambda path: self.workbench_text(run, path),
        )

    def workbench_text(self, run, path):
        """Current text of a workbench file for the effect line, or None (gone or unreadable)."""
        try:
            blob = self.backend.read(run["machine"], path)
        except Exception:
            return None
        return (
            base64.b64decode(blob["content"]).decode(errors="replace") if blob else None
        )

    def retry_memory(self, run_id):
        with self.workbench_lock(run_id):
            run = self.load(run_id)
            if run.get("phase") != "repaired" or not run.get("incident"):
                raise LGMError("Only an applied incident can be published")
            self.memory.publish(run["incident"])
            run["memory_status"] = "published"
            self.save(run)
            return run

    def reuse(self, run_id, incident):
        # Retrieval is only a suggestion. Fetching current authority is the
        # caller's responsibility, and this path still performs normal lab checks.
        run = self.load(run_id)
        if (
            incident.get("status") != "applied"
            or incident.get("guard", {}).get("status") != "active"
        ):
            raise LGMError(
                "The authoritative incident is disabled or no longer applicable"
            )
        if incident.get("environment", {}).get("backend") != run["backend"]:
            raise LGMError("Prior incident belongs to another backend/environment")
        if incident.get("environment", {}).get("id") != run["environment_id"]:
            raise LGMError(
                "Prior incident belongs to another registered project environment"
            )
        if incident.get("protected_check_fingerprint") != digest(run["contracts"]["b"]):
            raise LGMError("Prior incident's protected check contract does not match")
        recipe = incident["repair"]
        if recipe["path"] not in run["repair_paths"]:
            raise LGMError("Prior repair resource is outside this incident's scope")
        for observed in reversed(run.get("investigation", {}).get("observed", [])):
            if not observed["check"]["passed"]:
                continue
            candidate = dict(
                recipe,
                from_checkpoint=observed["checkpoint"],
                explanation="Prior verified experience; revalidated against this run's checks",
            )
            material = self.materialize(run, candidate)
            if recipe["op"] == "restore_file" and digest(
                material["blob"]
            ) != incident.get("repair_material_fingerprint"):
                continue
            return self.verify_repair(run_id, candidate)
        raise LGMError("No current known-good material matches the prior repair")


def describe_incident(task, action, pre_image, harm, op, path, task_passed, read=None):
    """Incident text built from the run, no model: what was asked, the breaking step, the
    harm the bystander check printed, the repair, and what the breaking step did (lgm.effects,
    Pinecone attempt 2). Pinecone embeds this text."""
    kind = action.get("kind")
    if kind == "execute":
        step = "run " + redacted_snippet(action.get("command"), 160)
    else:
        step = (
            {"write_file": "write", "delete_file": "delete"}.get(kind, kind)
            + " "
            + path
        )
    if kind == "write_file":
        before = set((pre_image or "").splitlines())
        added = [
            line
            for line in (action.get("content") or "").splitlines()
            if line.strip() and line not in before
        ]
        added = redacted_snippet("\n".join(added[:2]), 200)
        if added:
            step += f"; added: '{added}'"
    hurt = "; ".join(
        f"{name}: {redacted_snippet(out, 200) or 'failed'}" for name, out in harm
    )
    text = (
        f"Task: {redacted_snippet(task, 160).rstrip('.')}. Breaking step: {step}.\n"
        f"Harm: {hurt or 'the bystander check failed'}.\n"
        f"Repair: {op} {path}. Task check after repair: "
        f"{'passed' if task_passed else 'failed'}."
    )
    effect = describe_effect(
        action,
        lambda p: pre_image if p == path else (read(p) if read else None),
        pre_image if kind == "write_file" else None,
    )
    from .server import redact  # lazy: lgm.server imports the controller

    return text + (f"\nEffect: {redact(effect)}." if effect else "")


def symptom(check):
    return digest(
        [
            {
                key: case.get(key)
                for key in ("name", "passed", "exit_status", "stdout", "stderr")
            }
            for case in check["cases"]
        ]
    )


def leaves(value, prefix=()):
    if not isinstance(value, dict):
        return {prefix: value} if prefix else {}
    out = {}
    for key, item in value.items():
        out.update(leaves(item, prefix + (key,)))
    return out
