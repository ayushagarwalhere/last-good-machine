"""Experimental Sprites backend. Requires a real passed platform gate receipt."""

import base64
import json
import time
from contextlib import contextmanager
from pathlib import Path

from .common import LGMError, identifier, relative_path, valid_id
from .backends import CASE_TIMEOUT
from .guards import command_parts
from .platform_gate import CONFIRM_ATTEMPTS, CONFIRM_DELAY_S, DENY_ALL
from .sprites import API_VERSION, ARGS_TOTAL, PlatformError, Sprites, split_arg


class SpriteBackend:
    kind = "sprites-experimental"
    supports_agent = True

    def __init__(self, store, token, gate_receipt, prefixes, api=None):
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
        self.store, self.api = store, api or Sprites(token)
        self.prefixes = [relative_path(p) for p in prefixes]
        if not self.prefixes:
            raise LGMError(
                "Declare the bounded filesystem scope before cloud execution"
            )
        self.code = (Path(__file__).parent / "worker.py").read_text(encoding="utf-8")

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
        self.isolation(machine)
        return machine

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
                return {"exit_status": 0, "stdout": "\n".join(self.manifest(machine)), "stderr": ""}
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
        return self.worker(machine, {"op": "check", "spec": spec, "case_timeout": CASE_TIMEOUT})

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
        source = self.store.get("cloud-checkpoint", checkpoint)
        lab = identifier("lgm-lab")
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
            result = self.api.request(
                "POST",
                f"/sprites/{source['machine']}/fork",
                {"id": checkpoint, "new_sprite_name": lab, "ephemeral_disk": False},
            ).body
            if (
                not isinstance(result, list)
                or not result
                or result[-1].get("type") != "fork"
            ):
                raise LGMError("Cloud fork stream is incomplete")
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
            yield (
                lab,
                {
                    "kind": "sprite-policy-observed",
                    "host_egress_verified": True,
                    "policy": DENY_ALL,
                    "probe": network,
                    "lab": lab,
                },
            )
        finally:
            self.delete_owned(lab, source["machine"])

    def isolation(self, machine):
        code = (Path(__file__).parent / "probes/connectors.py").read_text(
            encoding="utf-8"
        )
        result = self.api.exec_python(machine, code, "isolation")
        if (
            result.get("memory_connectors_accessible") is not False
            or result.get("accessible_connector_count") != 0
        ):
            raise LGMError("Workbench/lab memory connector isolation is unconfirmed")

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
        self.api.request(
            "POST", f"/sprites/{machine}/checkpoints/{checkpoint}/restore", {}
        )
