"""Experimental Sprites backend. Requires a real passed platform gate receipt."""

import base64
import json
import time
from collections import deque
from contextlib import contextmanager, nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .backends import CASE_TIMEOUT
from .common import LGMError, identifier, relative_path, valid_id
from .guards import command_parts
from .platform_gate import CONFIRM_ATTEMPTS, CONFIRM_DELAY_S, DENY_ALL
from .sprites import API_VERSION, ARGS_TOTAL, PlatformError, Sprites, split_arg

FORKS_PER_MINUTE = 30  # platform limit per source Sprite (openapi fork_sprite)
FORK_RETRIES = 4
FORK_BACKOFF_S = 2.0
IST = timezone(timedelta(hours=5, minutes=30))


class SpriteBackend:
    kind = "sprites-experimental"
    driver = "sprites-api"  # a token-holding driver (the laptop) called the public API
    supports_agent = True

    def __init__(self, store, token, gate_receipt, prefixes, api=None):
        self.require_gate(gate_receipt)
        self.store, self.api = store, api or Sprites(token)
        self.prefixes = [relative_path(p) for p in prefixes]
        if not self.prefixes:
            raise LGMError(
                "Declare the bounded filesystem scope before cloud execution"
            )
        self.code = (Path(__file__).parent / "worker.py").read_text(encoding="utf-8")
        self.fork_times = {}  # source -> deque of recent fork start times
        self.leases = {}  # machine -> [depth, renewed_at]
        self.lease_errors = []
        self.controller = (
            None  # the Sprite running this code; held awake during lab work
        )

    @staticmethod
    def require_gate(gate_receipt):
        receipt = json.loads(Path(gate_receipt).read_text(encoding="utf-8"))
        if (
            receipt.get("status") != "passed"
            or receipt.get("cleanup") != "passed"
            or receipt.get("api_version") != API_VERSION
            or not receipt.get("checks")
            or any(v != "passed" for v in receipt["checks"].values())
        ):
            raise LGMError(
                "A real passed platform gate receipt is required for the experimental cloud backend"
            )

    def worker(self, machine, request):
        valid_id(machine)
        encoded = base64.b64encode(json.dumps(request).encode()).decode()
        if len(encoded) > ARGS_TOTAL:
            raise LGMError("Cloud worker request exceeds the bounded argument size")
        result = self.api.exec_python(
            machine, self.code, *split_arg(encoded), max_output_bytes=1600000
        )
        if result.get("worker_error") and request.get("op") != "perform":
            raise LGMError("Sprite worker failed: " + result["worker_error"])
        return result

    def create(self):
        machine = identifier("lgm-workbench")
        self.store.put(
            "cloud-resource",
            machine,
            {"name": machine, "role": "workbench", "status": "creation_intent"},
        )
        body = self.api.request(
            "POST",
            "/sprites",
            {
                "name": machine,
                "labels": ["lgm/workbench", "lgm/owned/" + machine],
                "url_settings": {"auth": "sprite"},
            },
        ).body
        if body.get("backend") != "sprites_2":
            raise LGMError("Sprites 2 is required")
        self.store.put(
            "cloud-resource",
            machine,
            {"name": machine, "role": "workbench", "status": "created"},
        )
        try:
            self.deny_all(machine)
            self.isolation(machine, self.bench_connectors)
        except (LGMError, PlatformError):
            try:
                self.delete_owned(machine)  # never leave an unchecked bench behind
            except (LGMError, PlatformError):
                pass  # the row stays "created", so the sweep still finds it
            raise
        return machine

    def deny_all(self, machine):
        # Set once on the workbench: forks copy the source's policy at fork time (openapi
        # fork_sprite), so every lab is born deny-all with no open window. Idea seen in
        # agarwal-tanmay-work/ask-me-later; we add the per-lab read-back, probe and audit.
        self.api.request("POST", f"/sprites/{machine}/policy/network", DENY_ALL)
        if (
            self.api.request("GET", f"/sprites/{machine}/policy/network").body
            != DENY_ALL
        ):
            raise LGMError("Workbench deny-all policy is unconfirmed")

    def read(self, machine, path):
        return self.worker(machine, {"op": "read", "path": self.scoped(path)})["blob"]

    def write(self, machine, path, blob):
        self.worker(machine, {"op": "write", "path": self.scoped(path), "blob": blob})

    def manifest(self, machine):
        return self.worker(machine, {"op": "manifest", "prefixes": self.prefixes})[
            "manifest"
        ]

    def perform(self, machine, action):
        if "path" in action:
            self.scoped(action["path"])
        if action.get("kind") == "execute":
            executable, paths = command_parts(action["command"])
            for path in paths:
                self.scoped(path)
            if executable == "ls":
                # Match the local backend: list the registered workspace files (a real bare ls hides .local).
                return {
                    "exit_status": 0,
                    "stdout": "\n".join(self.manifest(machine)),
                    "stderr": "",
                }
        return self.worker(machine, {"op": "perform", "action": action})

    def scoped(self, path):
        value = relative_path(path)
        if not any(
            value == prefix or value.startswith(prefix + "/")
            for prefix in self.prefixes
        ):
            raise LGMError("Resource is outside the registered cloud filesystem scope")
        if ".venv" in value.split("/") or "__pycache__" in value.split("/"):
            raise LGMError("Environment and cache writes are outside v1 repair scope")
        return value

    def check(self, machine, spec):
        self.scoped(spec["program"])
        return self.worker(
            machine, {"op": "check", "spec": spec, "case_timeout": CASE_TIMEOUT}
        )

    def checkpoint(self, machine, label=""):
        key = identifier("checkpoint")
        self.store.put(
            "cloud-checkpoint", key, {"machine": machine, "status": "intent"}
        )
        self.api.request(
            "POST",
            f"/sprites/{machine}/checkpoint",
            {"id": key, "comment": label[:512]},
        )
        body = self.api.request("GET", f"/sprites/{machine}/checkpoints/{key}").body
        if body.get("id") != key:
            raise LGMError("Cloud checkpoint was not confirmed")
        self.store.put(
            "cloud-checkpoint", key, {"machine": machine, "status": "created"}
        )
        return key

    @contextmanager
    def fork(self, checkpoint):
        # Drills run in a background thread, which does not count as activity on the controller.
        with self.awake(self.controller) if self.controller else nullcontext():
            with self.lab(checkpoint) as lab:
                yield lab

    @contextmanager
    def lab(self, checkpoint):
        source = self.store.get("cloud-checkpoint", checkpoint)
        lab = identifier("lgm-lab")
        evidence = {}
        born_ms = int(time.time() * 1000)
        self.store.put(
            "cloud-resource",
            lab,
            {
                "name": lab,
                "source": source["machine"],
                "role": "lab",
                "status": "creation_intent",
            },
        )
        try:
            started = time.monotonic()
            result = self.fork_call(source["machine"], checkpoint, lab)
            fork_ms = round((time.monotonic() - started) * 1000)
            if isinstance(result, list):
                if not result or result[-1].get("type") != "fork":
                    raise LGMError("Cloud fork stream is incomplete")
            else:
                # The in-Sprite control route answers without the fork stream: confirm the lab exists.
                self.api.request("GET", "/sprites/" + lab)
            inherited = (
                self.api.request("GET", f"/sprites/{lab}/policy/network").body
                == DENY_ALL
            )
            if not inherited:
                # Fallback for a workbench made before deny_all() existed, or a source whose
                # policy changed: close the gap now, before any lab code runs.
                self.api.request("POST", f"/sprites/{lab}/policy/network", DENY_ALL)
                if (
                    self.api.request("GET", f"/sprites/{lab}/policy/network").body
                    != DENY_ALL
                ):
                    raise LGMError("Lab deny-all policy is unconfirmed")
            self.isolation(lab)
            probe = (Path(__file__).parent / "probes/network.py").read_text(
                encoding="utf-8"
            )
            network = self.api.exec_python(lab, probe)
            if (
                network.get("https", {}).get("outcome") != "dns_refused_or_unavailable"
                or network.get("raw_ip", {}).get("outcome")
                != "connection_refused_or_unavailable"
            ):
                raise LGMError("Lab egress probe did not observe blocked access")
            self.store.put(
                "cloud-resource",
                lab,
                {
                    "name": lab,
                    "source": source["machine"],
                    "role": "lab",
                    "status": "created",
                },
            )
            evidence.update(
                {
                    "kind": "sprite-policy-observed",
                    "host_egress_verified": True,
                    "policy": DENY_ALL,
                    "policy_inherited": inherited,
                    "probe": network,
                    "lab": lab,
                    # LGM-measured on the driver's side (the platform reports no timings).
                    "fork_ms": fork_ms,
                    "ready_ms": round((time.monotonic() - started) * 1000),
                }
            )
            yield lab, evidence
        finally:
            if evidence:
                evidence["egress_audit"] = self.lab_audit(lab, born_ms)
            started = time.monotonic()
            self.delete_owned(lab, source["machine"])
            if evidence:
                evidence["destroy_ms"] = round((time.monotonic() - started) * 1000)

    def lab_audit(self, lab, since_ms):
        """Fly's egress audit for a lab, read just before it is destroyed (best effort).

        Records land about a minute late and a destroyed lab's audit is gone (404), so a
        short lab's read often misses its own traffic: `covered_until_ms` says how far it reaches.
        """
        try:
            audit = self.egress_audit(lab, since_ms)
        except (LGMError, PlatformError) as error:
            return {"error": getattr(error, "code", "audit_failed")}
        audit["read_from"] = getattr(self.api, "audit_source", "sprites-api")
        return audit

    def fork_call(self, source, checkpoint, lab):
        """Fork with the platform's 30/min/source limit and 409 fork_source_busy retries.

        A 409 or 429 means no fork was made, so retrying is safe (unlike a lost response).
        """
        recent = self.fork_times.setdefault(source, deque())
        for attempt in range(FORK_RETRIES):
            while len(recent) >= FORKS_PER_MINUTE:
                wait = recent[0] + 60 - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                else:
                    recent.popleft()
            recent.append(time.monotonic())
            try:
                return self.api.request(
                    "POST",
                    f"/sprites/{source}/fork",
                    {"id": checkpoint, "new_sprite_name": lab, "ephemeral_disk": False},
                ).body
            except PlatformError as error:
                busy = error.status == 429 or (
                    error.status == 409 and error.reason == "fork_source_busy"
                )
                if not busy or attempt == FORK_RETRIES - 1:
                    raise
                time.sleep(FORK_BACKOFF_S * 2**attempt)

    @contextmanager
    def awake(self, machine):
        """Re-entrant keep-awake lease (renewed after 10 min) for the work inside."""
        lease = self.leases.setdefault(machine, [0, 0.0])
        if lease[0] == 0 or time.monotonic() - lease[1] > 600:
            try:
                self.api.request(
                    "POST", f"/sprites/{machine}/keep-awake", {"duration_ms": 900000}
                )
                lease[1] = time.monotonic()
            except PlatformError as error:
                # Best effort: a missing lease risks a nap, not wrong results; keep the reason.
                self.lease_errors.append({"machine": machine, "status": error.status})
        lease[0] += 1
        try:
            yield
        finally:
            lease[0] -= 1
            if lease[0] == 0:
                del self.leases[machine]
                try:
                    self.api.request("DELETE", f"/sprites/{machine}/keep-awake")
                except PlatformError as error:
                    self.lease_errors.append(
                        {"machine": machine, "status": error.status}
                    )

    def egress_audit(self, machine, since_ms, until_ms=None, run_id=None):
        """Fly-side record of refused egress (records land ~1 min late; read after that).

        Pattern seen in Pradumnasaraf/elves internal/bench/audit.go:41.
        """
        query = f"?since_ms={int(since_ms)}" + (
            "" if until_ms is None else f"&until_ms={int(until_ms)}"
        )
        events = (
            self.api.request(
                "GET", f"/sprites/{machine}/policy/network/audit{query}"
            ).body
            or []
        )
        denied = []
        for event in events:
            if event.get("type") != "egress":
                continue
            action = event.get("decision") or event.get("action")
            if action != "deny":
                continue
            denied.append(
                {
                    "time": (
                        datetime.fromtimestamp(event["at_ms"] / 1000, IST).isoformat()
                        if isinstance(event.get("at_ms"), (int, float))
                        else None
                    ),
                    "domain": event.get("authority")
                    or event.get("domain")
                    or event.get("host"),
                    "action": action,
                }
            )
        status = next((e for e in events if e.get("type") == "egress_audit_status"), {})
        result = {
            "kind": "sprite-egress-audit",
            "machine": machine,
            "since_ms": int(since_ms),
            "complete": status.get("status") == "complete",
            # Fly's own end of the window; traffic after it is not in this read (~1 min lag).
            "covered_until_ms": status.get("until_ms"),
            "read_at_ms": int(time.time() * 1000),
            "denied": denied,
        }
        if run_id:
            self.store.event(run_id, "egress-audit", result)
        return result

    # Labs always see no connector. The bench may see exactly these providers
    # (Claude Code's model connector, granted by name prefix lgm-workbench-), never memory.
    bench_connectors = frozenset()

    def isolation(self, machine, allowed=frozenset()):
        code = (Path(__file__).parent / "probes/connectors.py").read_text(
            encoding="utf-8"
        )
        result = self.api.exec_python(machine, code, "isolation")
        # A probe that sees nothing may omit the list (older probe shape); a count needs names.
        providers = result.get(
            "accessible_providers",
            [] if result.get("accessible_connector_count") == 0 else None,
        )
        if (
            result.get("memory_connectors_accessible") is not False
            or not isinstance(providers, list)
            or len(providers) != result.get("accessible_connector_count")
            or not set(providers) <= set(allowed)
        ):
            raise LGMError(
                "Workbench/lab memory connector isolation is unconfirmed: "
                + json.dumps(
                    {
                        k: result.get(k)
                        for k in (
                            "memory_connectors_accessible",
                            "accessible_connector_count",
                            "accessible_providers",
                        )
                    }
                )[:300]
            )
        return providers

    def delete_owned(self, machine, source=None):
        try:
            body = self.api.request("GET", "/sprites/" + machine).body
            owner = "lgm/owned/" + (source or machine)
            if owner not in body.get("labels", []):
                raise LGMError(
                    "Refusing to delete a Sprite without its ownership label"
                )
            self.api.request("DELETE", "/sprites/" + machine)
            # Deletion is asynchronous: the API can still return the Sprite briefly.
            # Kept: a re-used name answers 409 name_being_deleted until the 404 shows.
            for attempt in range(CONFIRM_ATTEMPTS):
                try:
                    self.api.request("GET", "/sprites/" + machine)
                except PlatformError as error:
                    if error.status != 404:
                        raise
                    break
                if attempt < CONFIRM_ATTEMPTS - 1:
                    time.sleep(CONFIRM_DELAY_S)
            else:
                raise LGMError("Cloud resource deletion was not confirmed")
        except PlatformError as error:
            if error.status != 404:
                raise
        self.store.put(
            "cloud-resource",
            machine,
            {
                "name": machine,
                "role": "lab" if source else "workbench",
                "status": "deleted",
            },
        )

    def checkpoint_read(self, checkpoint, path):
        with self.fork(checkpoint) as (lab, _):
            result = self.read(lab, path)
            if result is None:
                raise LGMError("Known-good resource does not exist")
            return result

    def restore(self, machine, checkpoint):
        source = self.store.get("cloud-checkpoint", checkpoint)
        if source["machine"] != machine:
            raise LGMError("Restore checkpoint belongs to another machine")
        with self.awake(machine):
            # Restoring a sleeping Sprite breaks it for ~2 min (lesson from
            # harshalranjhani/canary sprite-cage.ts): wake it with a no-op exec first.
            if (
                self.api.request("GET", "/sprites/" + machine).body.get("status")
                != "running"
            ):
                self.api.exec_python(machine, "print('{}')")
            self.api.request(
                "POST", f"/sprites/{machine}/checkpoints/{checkpoint}/restore", {}
            )


BENCH = "lgm-bench"
BENCH_SETUP = (
    "fly sprites create lgm-bench --label lgm-lab --skip-console && "
    "fly sprites network-policy set lgm-bench --file deny-all.json -y"
)


class SpriteEnvBackend(SpriteBackend):
    """The night on the controller Sprite itself, with no token (lgm.sprites.SpriteEnv).

    A Sprite cannot set any network policy (probe v5), and the free plan allows 3 Sprites,
    so the workbench is one kept bench, made once from the laptop with label lgm-lab and a
    deny-all policy (BENCH_SETUP). Each night restores it to its clean base checkpoint, and
    every lab is a fork of one of its checkpoints, born with its deny-all policy (probe v5b).
    Labels cannot be per run (a Sprite gives only labels it holds), so run ownership is kept
    in LGM's own store: only labs this store forked are destroyed, and never the bench or
    the controller.
    """

    driver = (
        "controller-sprite"  # recorded on every run: the loop ran on the controller
    )

    def __init__(self, store, prefixes, api, bench=BENCH):
        # No platform-gate receipt: every night re-checks live what it relies on (the
        # bench's deny-all read-back, isolation probe; per lab: inherited policy, egress probe).
        self.store, self.api, self.bench = store, api, valid_id(bench)
        self.prefixes = [relative_path(p) for p in prefixes]
        if not self.prefixes:
            raise LGMError(
                "Declare the bounded filesystem scope before cloud execution"
            )
        self.code = (Path(__file__).parent / "worker.py").read_text(encoding="utf-8")
        self.fork_times, self.leases, self.lease_errors = {}, {}, []
        self.controller = None
        api.audit_source = "inside-lab"  # no outside read of another Sprite's audit

    def base(self):
        try:
            return self.store.get("cloud-bench", self.bench)["base"]
        except LGMError:
            raise LGMError(
                f"Run `lgm cloud bench-init` once after making the bench ({BENCH_SETUP})"
            ) from None

    def deny_all(self, machine):
        # Read-only check: a Sprite cannot set policy; the bench got deny-all from the laptop.
        if (
            self.api.request("GET", f"/sprites/{machine}/policy/network").body
            != DENY_ALL
        ):
            raise LGMError(
                f"{machine} is not deny-all; set it from the laptop: {BENCH_SETUP}"
            )

    def bench_init(self):
        """Take the clean bench's base checkpoint (once, before the first night)."""
        self.deny_all(self.bench)
        self.isolation(self.bench, self.bench_connectors)
        key = self.checkpoint(self.bench, "lgm bench base")
        self.store.put("cloud-bench", self.bench, {"base": key})
        return key

    def create(self):
        """Tonight's workbench: the bench, restored to its base and re-checked."""
        base = self.base()
        # A lab left by a crashed night would hold the free plan's third Sprite.
        self.sweep_own_labs(delete=True)
        self.store.put(
            "cloud-resource",
            self.bench,
            {"name": self.bench, "role": "workbench", "status": "restoring"},
        )
        self.restore(self.bench, base)
        self.wait_running(self.bench)
        # Re-take the base so it stays inside the platform's last-100 checkpoints.
        fresh = self.checkpoint(self.bench, "lgm bench base")
        self.store.put("cloud-bench", self.bench, {"base": fresh, "previous": base})
        self.deny_all(self.bench)
        self.isolation(self.bench, self.bench_connectors)
        self.store.put(
            "cloud-resource",
            self.bench,
            {"name": self.bench, "role": "workbench", "status": "created"},
        )
        return self.bench

    def wait_running(self, machine, attempts=10, delay_s=3.0):
        for attempt in range(attempts):
            try:
                self.api.exec_python(machine, "print('{}')")
                return
            except PlatformError:
                if attempt == attempts - 1:
                    raise
                time.sleep(delay_s)

    def delete_owned(self, machine, source=None):
        if machine == self.bench:
            return  # kept; the next night restores it to its base
        try:
            record = self.store.get("cloud-resource", machine)
        except LGMError:
            record = {}
        if record.get("role") != "lab" or not machine.startswith("lgm-lab-"):
            raise LGMError("Refusing to delete a Sprite this controller did not fork")
        if record.get("status") == "deleted":
            return
        try:
            self.api.request("DELETE", "/sprites/" + machine)
        except PlatformError as error:
            if error.status != 404:
                raise
        for attempt in range(CONFIRM_ATTEMPTS):
            try:
                self.api.request("GET", "/sprites/" + machine)
            except PlatformError as error:
                if error.status in {404, 410}:
                    break
            if attempt < CONFIRM_ATTEMPTS - 1:
                time.sleep(CONFIRM_DELAY_S)
        else:
            raise LGMError("Cloud resource deletion was not confirmed")
        self.store.put(
            "cloud-resource",
            machine,
            {"name": machine, "source": source, "role": "lab", "status": "deleted"},
        )

    def sweep_own_labs(self, delete=False):
        """Labs this store forked and has not seen deleted (no org-wide list from a Sprite)."""
        found = []
        for record in self.store.list("cloud-resource"):
            if record.get("role") != "lab" or record.get("status") == "deleted":
                continue
            entry = {"name": record["name"], "status": record.get("status")}
            if delete:
                self.delete_owned(record["name"], record.get("source"))
            entry["deleted"] = delete
            found.append(entry)
        return {"labs": found, "source": "lgm-store"}
