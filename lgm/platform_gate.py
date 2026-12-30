"""Disposable, receipt-producing platform experiment. Never simulates a live pass."""

import hashlib
import json
import os
import re
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from .sprites import API_VERSION, Blocked, PlatformError, Sprites

CONFIRM_ATTEMPTS = 6
CONFIRM_DELAY_S = 2.0

DENY_ALL = {"rules": [{"domain": "*", "action": "deny"}]}
CHECKS = (
    "sprites_2",
    "checkpoint_fork",
    "source_preserved",
    "network_baseline",
    "fork_policy_inheritance",
    "lab_policy",
    "lab_network",
    "workbench_connector_isolation",
    "lab_connector_isolation",
    "box_controller",
)


def utc_now():
    return datetime.now(UTC).isoformat()


def load_settings(env_file=Path(".env")):
    """Simple KEY=value file; no interpolation, execution, or shell expansion."""
    settings = {}
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                raise PlatformError("invalid_env_file")
            key, value = line.split("=", 1)
            value = value.strip()
            if value[:1] in {"'", '"'} and value[-1:] == value[:1]:
                value = value[1:-1]
            settings[key.strip()] = value
    settings.update(os.environ)
    return settings


class Receipt:
    def __init__(self, root):
        run_id = uuid.uuid4().hex[:12]
        self.path = Path(root) / run_id / "receipt.json"
        self.path.parent.mkdir(parents=True, exist_ok=False)
        self.data = {
            "schema": 1,
            "run_id": run_id,
            "started_at": utc_now(),
            "api_version": API_VERSION,
            "evidence_kind": "live_platform_probe",
            "status": "incomplete",
            "checks": {name: "pending" for name in CHECKS},
            "resources": [],
            "operations": [],
            "cleanup": "not_needed",
        }
        self.save()

    def save(self):
        temp = self.path.with_suffix(".tmp")
        with temp.open("w", encoding="utf-8") as stream:
            json.dump(self.data, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(self.path)

    def check(self, name, passed, evidence=None):
        self.data["checks"][name] = "passed" if passed else "failed"
        if evidence is not None:
            self.data.setdefault("observations", {})[name] = evidence
        self.save()

    def operation(self, label, call):
        operation = {"label": label, "started_at": utc_now(), "status": "incomplete"}
        self.data["operations"].append(operation)
        self.save()
        start = time.monotonic()
        try:
            result = call()
            operation["status"] = "completed"
            # Only allowlisted metadata: never persist arbitrary API/exec bodies.
            if hasattr(result, "status"):
                operation["http_status"] = result.status
                request_id = result.request_id
                if request_id and re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}", request_id):
                    operation["request_id"] = request_id
            return result
        except PlatformError as error:
            operation.update(
                status="failed", error=error.code, http_status=error.status
            )
            raise
        finally:
            operation["duration_ms"] = round((time.monotonic() - start) * 1000)
            self.save()


class Gate:
    def __init__(self, client, receipt, box_id=""):
        self.client, self.receipt, self.box_id = client, receipt, box_id
        self.run_id = receipt.data["run_id"]
        self.label = "lgm/gate/" + self.run_id
        self.controller = "lgm-controller-" + self.run_id
        self.workbench = "lgm-workbench-" + self.run_id
        self.lab = "lgm-lab-" + self.run_id

    def api(self, label, method, path, body=None):
        return self.receipt.operation(
            label, lambda: self.client.request(method, path, body)
        )

    def probe(self, name, script, *args):
        code = (Path(__file__).parent / "probes" / (script + ".py")).read_text(
            encoding="utf-8"
        )
        self.receipt.data.setdefault("probe_sha256", {})[script] = hashlib.sha256(
            code.encode()
        ).hexdigest()
        return self.receipt.operation(
            name + ":" + script + ":" + ",".join(args[:1]),
            lambda: self.client.exec_python(name, code, *args),
        )

    def reserve(self, name):
        # Prove absence before recording an owned creation intent. Never delete a
        # pre-existing resource, even in the unlikely event of a random name collision.
        try:
            self.api("check_name_available", "GET", "/sprites/" + name)
        except PlatformError as error:
            if error.status != 404:
                raise
        else:
            raise PlatformError("sprite_name_collision")
        resource = {
            "name": name,
            "ownership_label": self.label,
            "status": "creation_intent",
        }
        self.receipt.data["resources"].append(resource)
        self.receipt.data["cleanup"] = "pending"
        self.receipt.save()
        return resource

    def create(self, name, role):
        resource = self.reserve(name)
        response = self.api(
            "create_" + role,
            "POST",
            "/sprites",
            {
                "name": name,
                "labels": [self.label, "lgm/" + role],
                "url_settings": {"auth": "sprite"},
            },
        )
        body = response.body
        if (
            not isinstance(body, dict)
            or body.get("name") != name
            or self.label not in body.get("labels", [])
        ):
            raise PlatformError("unconfirmed_sprite_creation")
        resource.update(status="created", id=body.get("id"))
        self.receipt.save()
        if body.get("backend") != "sprites_2":
            raise Blocked("sprites_2_required")
        return body

    def verify(self):
        self.create(self.controller, "controller")
        self.create(self.workbench, "workbench")
        self.receipt.check("sprites_2", True)

        # Box failure does not discard independent checkpoint/network evidence.
        # The exec API rejects empty argv items, so the optional ID is only sent when set.
        box = self.probe(
            self.controller, "connectors", "box", *[self.box_id] if self.box_id else []
        )
        safe_box = {
            key: box[key]
            for key in ("match", "http_status", "box_ok", "probe_error")
            if key in box
        }
        if isinstance(box.get("connection_id"), str) and re.fullmatch(
            r"[A-Za-z0-9_-]{1,160}", box["connection_id"]
        ):
            safe_box["connection_id"] = box["connection_id"]
        self.receipt.check("box_controller", box.get("box_ok") is True, safe_box)
        if box.get("match") in {"restricted", "available", "none", "ambiguous"}:
            self.receipt.data["checks"]["box_controller"] = "blocked"
            self.receipt.save()

        self.isolation(self.workbench, "workbench_connector_isolation")
        seed = self.probe(self.workbench, "filesystem", "seed", self.run_id)
        require(
            seed.get("matches_checkpoint") is True and seed.get("mode") == "0o755",
            "fixture_seed_failed",
        )
        baseline = self.probe(self.workbench, "network")
        source_policy = self.api(
            "read_source_policy", "GET", f"/sprites/{self.workbench}/policy/network"
        ).body

        checkpoint_id = "lgm-gate-" + self.run_id
        self.api(
            "checkpoint",
            "POST",
            f"/sprites/{self.workbench}/checkpoint",
            {
                "id": checkpoint_id,
                "comment": "LGM platform gate sample helper",
            },
        )
        checkpoint = self.api(
            "confirm_checkpoint",
            "GET",
            f"/sprites/{self.workbench}/checkpoints/{checkpoint_id}",
        ).body
        require(
            isinstance(checkpoint, dict) and checkpoint.get("id") == checkpoint_id,
            "checkpoint_not_confirmed",
        )
        self.receipt.data["checkpoint_id"] = checkpoint_id
        self.receipt.save()
        changed = self.probe(self.workbench, "filesystem", "mutate", self.run_id)
        require(
            changed.get("matches_checkpoint") is False
            and changed.get("mode") == "0o644",
            "fixture_mutation_failed",
        )

        resource = self.reserve(self.lab)
        fork = self.api(
            "fork_checkpoint",
            "POST",
            f"/sprites/{self.workbench}/fork",
            {
                "id": checkpoint_id,
                "new_sprite_name": self.lab,
                "ephemeral_disk": False,
            },
        ).body
        require(
            isinstance(fork, list) and bool(fork) and fork[-1].get("type") == "fork",
            "incomplete_fork_stream",
        )
        lab = self.api("confirm_fork", "GET", "/sprites/" + self.lab).body
        require(
            isinstance(lab, dict)
            and lab.get("name") == self.lab
            and self.label in lab.get("labels", []),
            "fork_not_confirmed",
        )
        resource.update(status="created", id=lab.get("id"))
        self.receipt.save()

        inherited = self.api(
            "read_inherited_lab_policy", "GET", f"/sprites/{self.lab}/policy/network"
        ).body
        self.receipt.check(
            "fork_policy_inheritance",
            inherited == source_policy,
            {"matches_source_policy": inherited == source_policy},
        )
        lab_baseline = self.probe(self.lab, "network")
        self.receipt.check(
            "network_baseline",
            all(
                observation.get(key, {}).get("outcome") == "connected"
                for observation in (baseline, lab_baseline)
                for key in ("https", "raw_ip")
            ),
            {"source": baseline, "lab": lab_baseline},
        )

        # Configure from outside the guest, inspect the effective policy, then run
        # fixed probes. No replayed or agent-generated code is executed at this gate.
        self.api(
            "deny_lab_egress", "POST", f"/sprites/{self.lab}/policy/network", DENY_ALL
        )
        policy = self.api(
            "read_lab_policy", "GET", f"/sprites/{self.lab}/policy/network"
        ).body
        self.receipt.check(
            "lab_policy", policy == DENY_ALL, {"deny_all_readback": policy == DENY_ALL}
        )
        require(policy == DENY_ALL, "lab_policy_mismatch")
        self.isolation(self.lab, "lab_connector_isolation")

        restored = self.probe(self.lab, "filesystem", "check", self.run_id)
        self.receipt.check(
            "checkpoint_fork",
            restored.get("matches_checkpoint") is True
            and restored.get("mode") == "0o755",
            restored,
        )
        final = self.probe(self.workbench, "filesystem", "check", self.run_id)
        self.receipt.check(
            "source_preserved",
            final.get("matches_checkpoint") is False and final.get("mode") == "0o644",
            final,
        )

        network = self.probe(self.lab, "network")
        baseline_ok = self.receipt.data["checks"]["network_baseline"] == "passed"
        blocked = (
            network.get("https", {}).get("outcome") == "dns_refused_or_unavailable"
            and network.get("raw_ip", {}).get("outcome")
            == "connection_refused_or_unavailable"
        )
        self.receipt.check("lab_network", baseline_ok and blocked, network)
        # Re-read after the probes so the receipt records policy around execution.
        require(
            self.api(
                "recheck_lab_policy", "GET", f"/sprites/{self.lab}/policy/network"
            ).body
            == DENY_ALL,
            "lab_policy_changed",
        )

    def isolation(self, name, check):
        result = self.probe(name, "connectors", "isolation")
        passed = result.get("memory_connectors_accessible") is False
        self.receipt.check(
            check,
            passed,
            {
                "memory_connectors_accessible": result.get(
                    "memory_connectors_accessible"
                )
            },
        )
        require(passed, "memory_connector_isolation_not_confirmed")

    def cleanup(self):
        clean = True
        # Delete the fork before its source checkpoint. Names were reserved by this
        # run; ownership labels are rechecked even after a timed-out create request.
        for resource in reversed(self.receipt.data["resources"]):
            name = resource["name"]
            if resource.get("status") == "deleted":
                continue
            try:
                try:
                    current = self.api(
                        "cleanup_inspect", "GET", "/sprites/" + name
                    ).body
                except PlatformError as error:
                    if error.status == 404:
                        resource["status"] = "deleted"
                        continue
                    raise
                require(
                    isinstance(current, dict)
                    and self.label in current.get("labels", []),
                    "cleanup_ownership_mismatch",
                )
                self.api("cleanup_delete", "DELETE", "/sprites/" + name)
                # Deletion is asynchronous: the API can still return the Sprite briefly.
                for attempt in range(CONFIRM_ATTEMPTS):
                    try:
                        self.api("cleanup_confirm_absent", "GET", "/sprites/" + name)
                    except PlatformError as error:
                        if error.status != 404:
                            raise
                        break
                    if attempt < CONFIRM_ATTEMPTS - 1:
                        time.sleep(CONFIRM_DELAY_S)
                else:
                    raise PlatformError("cleanup_not_confirmed")
                resource["status"] = "deleted"
            except PlatformError as error:
                resource.update(status="cleanup_failed", cleanup_error=error.code)
                clean = False
            finally:
                self.receipt.save()
        self.receipt.data["cleanup"] = "passed" if clean else "failed"
        self.receipt.save()
        return clean


def require(condition, code):
    if not condition:
        raise PlatformError(code)


def run_gate(settings, live=False, root=Path(".lgm/platform")):
    receipt = Receipt(root)
    token = settings.get("SPRITES_TOKEN", "").strip()
    if not token or not live:
        receipt.data.update(
            status="blocked",
            evidence_kind="preflight_only",
            blocker="missing_sprites_token" if not token else "live_flag_required",
            finished_at=utc_now(),
        )
        receipt.save()
        return receipt, 2
    gate = Gate(Sprites(token), receipt, settings.get("LGM_BOX_CONNECTION_ID", ""))
    outcome = "incomplete"
    try:
        gate.verify()
        checks = receipt.data["checks"].values()
        outcome = (
            "passed"
            if all(value == "passed" for value in checks)
            else ("blocked" if "blocked" in checks else "failed")
        )
    except Blocked as error:
        outcome = "blocked"
        receipt.data.update(blocker=error.code, http_status=error.status)
    except PlatformError as error:
        outcome = "failed"
        receipt.data.update(error=error.code, http_status=error.status)
    except KeyboardInterrupt:
        receipt.data.update(error="interrupted")
    except Exception:
        # Preserve cleanup and a conservative receipt, without leaking unexpected
        # exception text that may include a credential or provider response.
        receipt.data.update(error="unexpected_probe_error")
    finally:
        receipt.data["status"] = outcome if gate.cleanup() else "incomplete"
        receipt.data["finished_at"] = utc_now()
        receipt.save()
    status = receipt.data["status"]
    return receipt, 0 if status == "passed" else (2 if status == "blocked" else 1)


def cleanup_receipt(path, settings):
    """Recover cleanup after an interrupted process, using the persisted intent."""
    data = json.loads(path.read_text(encoding="utf-8"))
    require(
        isinstance(data, dict)
        and data.get("schema") == 1
        and isinstance(data.get("run_id"), str)
        and re.fullmatch(r"[a-f0-9]{12}", data["run_id"])
        and isinstance(data.get("resources"), list)
        and isinstance(data.get("operations"), list)
        and isinstance(data.get("checks"), dict),
        "invalid_receipt",
    )
    token = settings.get("SPRITES_TOKEN", "").strip()
    if not token:
        raise Blocked("missing_sprites_token")
    receipt = Receipt.__new__(Receipt)
    receipt.data, receipt.path = data, path
    gate = Gate(Sprites(token), receipt)
    allowed = {gate.controller, gate.workbench, gate.lab}
    require(
        all(
            isinstance(resource, dict)
            and resource.get("name") in allowed
            and resource.get("ownership_label") == gate.label
            for resource in data.get("resources", [])
        ),
        "invalid_resource_intent",
    )
    clean = gate.cleanup()
    # Cleanup alone can never upgrade incomplete evidence into a passed gate.
    if not clean:
        receipt.data["status"] = "incomplete"
    receipt.save()
    return receipt, 0 if clean else 1
