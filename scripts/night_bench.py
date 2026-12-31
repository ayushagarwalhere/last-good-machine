"""Shared timing harness for docker_baseline.py and measure_sprites.py.

Both scripts record the same sample night (lgm/fixture.py, culprit delete-helper,
6 actions; N counts actions, so N=7/24/50 add 1/18/44 no-op `true` commands split
around the culprit) through the real Controller, then run the real investigate() bisect. Only the
backend differs. Timings come from wrapping the backend's own methods.
"""

import base64
import statistics
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lgm import fixture  # noqa: E402
from lgm.controller import Controller  # noqa: E402
from lgm.memory import LocalMemory, MemoryManager  # noqa: E402
from lgm.store import Store  # noqa: E402

BASE_N = len(fixture.actions("delete-helper"))  # the 6-action sample night


def night(n):
    """The sample night padded to n actions with no-op commands around the culprit."""
    base = fixture.actions("delete-helper")
    if n < BASE_N:
        raise ValueError(f"N must be at least {BASE_N}")
    culprit = fixture.CULPRIT_POSITION["delete-helper"] - 1
    pad = n - BASE_N
    filler = [
        {"kind": "execute", "command": "true", "description": f"Filler command {i + 1}"}
        for i in range(pad)
    ]
    # Half the filler before the culprit, half after, so it lands mid-night.
    return base[:culprit] + filler[: pad // 2] + base[culprit:] + filler[pad // 2 :]


def stats(values):
    if not values:
        return None
    ordered = sorted(values)
    p95 = ordered[min(len(ordered) - 1, round(0.95 * (len(ordered) - 1)))]
    return {
        "n": len(ordered),
        "p50": round(statistics.median(ordered), 3),
        "p95": round(p95, 3),
        "max": round(ordered[-1], 3),
    }


class Timed:
    """Wraps a backend: records checkpoint, fork, lab check and policy timings."""

    def __init__(self, backend, is_lab):
        self.backend, self.is_lab = backend, is_lab
        self.samples = {
            "checkpoint_ms": [],
            "lab_ready_s": [],
            "lab_check_s": [],
            "lab_total_s": [],
        }
        original_checkpoint, original_fork, original_check = (
            backend.checkpoint,
            backend.fork,
            backend.check,
        )

        def checkpoint(machine, label=""):
            start = time.perf_counter()
            try:
                return original_checkpoint(machine, label)
            finally:
                self.samples["checkpoint_ms"].append(
                    (time.perf_counter() - start) * 1000
                )

        def check(machine, spec):
            start = time.perf_counter()
            try:
                return original_check(machine, spec)
            finally:
                if self.is_lab(machine):
                    self.samples["lab_check_s"].append(time.perf_counter() - start)

        timed = self

        class Fork:
            def __init__(self, checkpoint_id):
                self.inner = original_fork(checkpoint_id)

            def __enter__(self):
                self.start = time.perf_counter()
                value = self.inner.__enter__()
                timed.samples["lab_ready_s"].append(time.perf_counter() - self.start)
                return value

            def __exit__(self, *exc):
                try:
                    return self.inner.__exit__(*exc)
                finally:
                    timed.samples["lab_total_s"].append(
                        time.perf_counter() - self.start
                    )

        backend.checkpoint, backend.fork, backend.check = checkpoint, Fork, check


def run_night(state, backend, n, is_lab, use_venvs=False):
    """Record an n-action night on backend and investigate it. Returns timings."""
    store = Store(Path(state) / "controller")
    controller = Controller(
        store, backend, MemoryManager(store, LocalMemory(Path(state) / "memory"))
    )
    timed = Timed(backend, is_lab)
    started = time.perf_counter()
    machine = backend.create()
    for path, (content, mode) in fixture.initial_files("sample").items():
        backend.write(
            machine,
            path,
            {"content": base64.b64encode(content.encode()).decode(), "mode": mode},
        )
    run = controller.start(
        machine,
        fixture.contracts(use_venvs),
        ["project-a/app.py"],
        fixture.REPAIR_PATHS,
        f"Timing night N={n}",
        "timing-harness",
    )
    run["max_actions"] = n  # harness only: the product caps real runs at 24 actions
    controller.save(run)
    recorded = time.perf_counter()
    action_checkpoint_ms = []
    for action in night(n):
        before = len(timed.samples["checkpoint_ms"])
        controller.act(run["id"], action)
        action_checkpoint_ms += timed.samples["checkpoint_ms"][before:]
    run = controller.finish(run["id"])
    finished = time.perf_counter()
    if run["phase"] != "regression":
        raise RuntimeError(
            "The night did not reproduce the regression: " + run["phase"]
        )
    investigation_start = time.perf_counter()
    report = controller.investigate(run["id"])
    done = time.perf_counter()
    numbers = {a["id"]: a["number"] for a in controller.load(run["id"])["actions"]}
    culprit = next(
        (
            a["number"]
            for a in controller.load(run["id"])["actions"]
            if a["input"].get("command") == "rm .local/bin/lgm-report"
        ),
        None,
    )
    found = (
        numbers.get(report["transitions"][0]["action_id"])
        if report["transitions"]
        else None
    )
    return SimpleNamespace(
        machine=machine,
        run_id=run["id"],
        result={
            "n_actions": n,
            "investigation_status": report["status"],
            "labs": len(timed.samples["lab_total_s"]),
            "tests_used": report["tests_used"],
            "culprit_action": culprit,
            "found_action": found,
            "action_checkpoint_ms": stats(action_checkpoint_ms),
            "lab_ready_s": stats(timed.samples["lab_ready_s"]),
            "lab_check_s": stats(timed.samples["lab_check_s"]),
            "lab_total_s": stats(timed.samples["lab_total_s"]),
            "setup_s": round(recorded - started, 3),
            "record_night_s": round(finished - recorded, 3),
            "investigation_s": round(done - investigation_start, 3),
            "investigation_min": round((done - investigation_start) / 60, 3),
        },
    )
