"""Bounded recording, exhaustive investigation, and selective repair."""

import base64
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
from .guards import assess, targets


class BudgetExpired(LGMError):
    pass


class Controller:
    def __init__(self, store, backend, memory):
        self.store, self.backend, self.memory = store, backend, memory

    def load(self, run_id):
        run = self.store.get("run", run_id)
        if run["backend"] != self.backend.kind:
            raise LGMError("Select the backend and state directory that own this run")
        return run

    def save(self, run):
        self.store.put("run", run["id"], run)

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
        self.store.event(run["id"], "check", result)
        return result

    @contextmanager
    def workbench_lock(self, run_id):
        run = self.load(run_id)
        with self.store.lock("machine-" + digest(run["machine"])[:24]):
            yield

    def start(self, machine, *args, **kwargs):
        with self.store.lock("machine-" + digest(machine)[:24]):
            closed = {"healthy", "repaired", "baseline_failed", "task_failed"}
            if any(
                r["machine"] == machine and r["phase"] not in closed
                for r in self.store.list("run")
            ):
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
                if action.get("kind") == "check_projects":
                    checks = {
                        name: self.checked(run, run["machine"], name, "agent_check")
                        for name in ("a", "b")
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
            except Exception:
                run["phase"] = "incomplete"
                record.update(
                    status="incomplete",
                    error="Tool dispatch or checkpoint receipt was interrupted",
                )
                raise
            finally:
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
                run["phase"] = (
                    "task_failed"
                    if not checks["a"]["passed"]
                    else ("healthy" if checks["b"]["passed"] else "regression")
                )
                return run
            finally:
                self.save(run)

    def investigate(self, run_id, max_tests=64, seconds=None):
        if seconds is None:
            # One cloud lab test (fork, policy, probes, check, delete) measured ~20-30 s.
            seconds = 120 if self.backend.kind == "local-simulation" else 600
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
            deadline = time.monotonic() + seconds

            def test(checkpoint, action=None):
                if report["tests_used"] >= max_tests or time.monotonic() >= deadline:
                    raise BudgetExpired("Investigation budget exhausted")
                report["tests_used"] += 1
                with self.backend.fork(checkpoint) as (lab, isolation):
                    if action is not None:
                        if action.get("kind") == "check_projects":
                            if report["tests_used"] + 2 > max_tests:
                                raise BudgetExpired("Replay check budget exhausted")
                            report["tests_used"] += 2
                            replay_checks = {
                                name: self.checked(
                                    run, lab, name, "replayed_registered_check"
                                )
                                for name in ("a", "b")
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
                    if time.monotonic() >= deadline:
                        raise BudgetExpired("Investigation time budget exhausted")
                    return evidence

            try:
                for state in run["states"]:
                    observation = test(state["checkpoint"])
                    report["observed"].append(dict(state, **observation))
                    self.save(run)
                unstable = False
                unresolved = False
                for previous, current in zip(
                    report["observed"], report["observed"][1:]
                ):
                    if not previous["check"]["passed"] or current["check"]["passed"]:
                        continue
                    transition = {
                        "action_id": current["action_id"],
                        "before": previous["checkpoint"],
                        "after": current["checkpoint"],
                        "status": "observed",
                        "boundary_repeats": [],
                    }
                    report["transitions"].append(transition)
                    repeats = [
                        test(previous["checkpoint"]),
                        test(current["checkpoint"]),
                        test(previous["checkpoint"]),
                        test(current["checkpoint"]),
                    ]
                    transition["boundary_repeats"] = repeats
                    if any(
                        item["check"]["passed"] != (i % 2 == 0)
                        or symptom(item["check"])
                        != symptom((previous if i % 2 == 0 else current)["check"])
                        for i, item in enumerate(repeats)
                    ):
                        transition["status"] = "unstable"
                        unstable = True
                    else:
                        action = next(
                            a["input"]
                            for a in run["actions"]
                            if a["id"] == current["action_id"]
                        )
                        replay = test(previous["checkpoint"], action)
                        transition["replay"] = replay
                        same = not replay["check"]["passed"] and symptom(
                            replay["check"]
                        ) == symptom(current["check"])
                        transition["status"] = "reproduced" if same else "unresolved"
                        unresolved = unresolved or not same
                    self.save(run)
                report["status"] = (
                    "unstable"
                    if unstable
                    else (
                        "unresolved"
                        if unresolved or not report["transitions"]
                        else "reproduced"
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
        }:
            raise LGMError("Unknown repair proposal fields")
        path = relative_path(proposal.get("path"))
        if path not in run["repair_paths"]:
            raise LGMError("Repair path is outside the declared resource scope")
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
            blob = self.backend.checkpoint_read(proposal["from_checkpoint"], path)
            return {"path": path, "blob": blob, "expected": "missing"}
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

    def apply_material(self, machine, material):
        if "blob" in material:
            if self.backend.read(machine, material["path"]) is not None:
                raise LGMError(
                    "Deleted-file repair requires the current file to be absent"
                )
            self.backend.write(machine, material["path"], material["blob"])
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
            all(c["passed"] for c in checks.values())
            and sources_intact
            and diff == [material["path"]]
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
            if len(run["proposals"]) >= 3:
                raise LGMError("Three repair proposals is the incident limit")
            self.assert_final(run)
            candidate = {
                "id": identifier("proposal"),
                "proposal": proposal,
                "status": "incomplete",
                "created_at": now(),
                "verification": [],
            }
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
                self.save(run)
                self.store.event(run_id, "repair_proposal", candidate)
            return candidate

    def preview_rewind(self, run_id):
        with self.workbench_lock(run_id):
            run = self.load(run_id)
            if (
                run["phase"] not in {"investigated", "awaiting_approval"}
                or len(run["proposals"]) >= 3
            ):
                raise LGMError(
                    "Rewind preview is unavailable in this phase or proposal budget"
                )
            self.assert_final(run)
            candidate = {
                "id": identifier("proposal"),
                "proposal": {
                    "op": "full_rewind_preview",
                    "explanation": "Tempting full rollback loses the requested upgrade",
                },
                "status": "incomplete",
                "created_at": now(),
            }
            run["proposals"].append(candidate)
            self.save(run)
            try:
                with self.backend.fork(run["states"][0]["checkpoint"]) as (
                    lab,
                    isolation,
                ):
                    checks = {
                        name: self.checked(run, lab, name, "rewind_preview")
                        for name in ("a", "b")
                    }
                    candidate.update(
                        status="rejected",
                        reason="Full rewind is unsupported and fails task acceptance"
                        if not checks["a"]["passed"]
                        else "Full rewind is outside the selective repair primitives",
                        checks=checks,
                        isolation=isolation,
                    )
            finally:
                self.save(run)
                self.store.event(run_id, "rewind_preview", candidate)
            return candidate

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
                    or not all(c["passed"] for c in repeat.values())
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
                self.save(run)
                self.store.event(run_id, "application", receipt)
                raise LGMError(
                    "Repair application failed; inspect the rollback receipt"
                ) from None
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
            "summary": f"Project B failed after a recorded action changed {resource}. Selective repair preserved Project A's upgrade.",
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
