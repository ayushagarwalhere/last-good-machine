"""Seeded fault injection against the in-memory fake Sprites API. NOT real platform receipts.

Each schedule records a workbench run (baseline + n actions, one of which deletes Project
B's helper), then investigates it while the fake injects 409/429/5xx, timeouts, resets
before and after the call, kills mid-fork, cut fork streams, open/ignored policies, slow
deletes and flaky checks. After every schedule the same invariants must hold:

- no lab leaks: every lab the platform made is gone, or its journal row is not "deleted"
  (so the sweep and the operator can see it);
- the owner's workbench is never restored or deleted by an investigation;
- no code runs on any Sprite before its deny-all policy was read back;
- the culprit is the true one, or the run is marked incomplete/unresolved, never wrong;
- retries are bounded (fork <= FORK_RETRIES, one DELETE per Sprite, bounded sleep);
- errors are typed and never carry the token, "Bearer" or a host path;
- the workbench lock is released, and a crashed investigation re-runs to the right answer.
"""

import base64
import io
import json
import random
import socket
import tempfile
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from lgm import cloud
from lgm.cloud import FORK_RETRIES, SpriteBackend
from lgm.common import LGMError
from lgm.controller import Controller
from lgm.platform_gate import CONFIRM_ATTEMPTS, CONFIRM_DELAY_S, DENY_ALL
from lgm.sprites import (
    API_URL,
    API_VERSION,
    MAX_RESPONSE,
    Blocked,
    NoRedirects,
    PlatformError,
    Sprites,
)
from tests.fake_sprites import (
    APPLIES,
    GOOD_STDOUT,
    HELPER,
    PROGRAM,
    RECOVERABLE,
    SECRET_PATH,
    TOKEN,
    FakeClock,
    FakeSprites,
    Faults,
    MemoryStore,
    leaky_body,
)

TOTAL = {"faults": 0, "schedules": 0}  # read by tests/conftest.py for the summary line
CASE = {"name": "report", "args": [], "exit_status": 0, "stdout": GOOD_STDOUT}
SPEC_B = {
    "id": "contract-b",
    "program": PROGRAM,
    "project": "project-b",
    "cases": [CASE],
}
SPEC_A = dict(SPEC_B, id="contract-a")
_TEMP = tempfile.TemporaryDirectory()
RECEIPT = Path(_TEMP.name) / "receipt.json"
RECEIPT.write_text(
    json.dumps(
        {
            "status": "passed",
            "cleanup": "passed",
            "api_version": API_VERSION,
            "checks": {"gate": "passed"},
        }
    ),
    encoding="utf-8",
)


def tearDownModule():
    _TEMP.cleanup()


def blob(text):
    return {"content": base64.b64encode(text.encode()).decode(), "mode": 420}


def make_backend(api, store, controller=None):
    backend = SpriteBackend(
        store, "unused", RECEIPT, ["project-a", "project-b"], api=api
    )
    if controller:
        api.add(controller, ["lgm/controller"], policy=DENY_ALL)["verified"] = True
        backend.controller = controller
    return backend


def record(api, backend, store, n, culprit, read_only=()):
    """Record a regression run on a fresh workbench with no faults; return (run, machine)."""
    with api.quiet():
        machine = backend.create()
        backend.write(machine, HELPER, blob("ok"))
        backend.write(machine, PROGRAM, blob("print(report)"))
        backend.write(machine, "project-a/app.py", blob("v0"))
        states = [
            {
                "checkpoint": backend.checkpoint(machine, "Baseline"),
                "action_id": None,
                "label": "Baseline",
            }
        ]
        actions = []
        for i in range(1, n + 1):
            if i == culprit:
                action, writes = (
                    {"kind": "write_file", "path": HELPER, "content": "tidied"},
                    [HELPER],
                )
            elif i in read_only:
                action, writes = {"kind": "read_file", "path": "project-a/app.py"}, []
            else:
                path = f"project-a/f{i}.py"
                action, writes = (
                    {"kind": "write_file", "path": path, "content": f"v{i}"},
                    [path],
                )
            backend.perform(machine, action)
            actions.append(
                {
                    "id": f"action-{i}",
                    "number": i,
                    "input": action,
                    "write_set": writes,
                    "status": "complete",
                }
            )
            states.append(
                {
                    "checkpoint": backend.checkpoint(machine),
                    "action_id": f"action-{i}",
                    "label": f"Action {i}",
                }
            )
        final = backend.check(machine, SPEC_B)
    assert not final["passed"]
    run = {
        "id": "run-faults",
        "backend": backend.kind,
        "machine": machine,
        "phase": "regression",
        "contracts": {"a": SPEC_A, "b": SPEC_B},
        "states": states,
        "actions": actions,
        "final_checks": {"b": final},
    }
    store.put("run", run["id"], run)
    api.protected.add(machine)
    return run, machine


def investigate(api, backend, store, clock, max_tests=64):
    """Return (report, error). Only typed errors may escape."""
    with patch.object(cloud, "time", clock):
        try:
            return Controller(store, backend, None).investigate(
                "run-faults", max_tests=max_tests
            ), None
        except (PlatformError, LGMError) as error:
            return None, error


def found(report):
    return next(
        (t["action_id"] for t in report["transitions"] if t["status"] == "reproduced"),
        None,
    )


class Invariants:
    def assert_no_secrets(self, *texts):
        for text in texts:
            for secret in (TOKEN, SECRET_PATH, "Bearer"):
                self.assertNotIn(secret, text)

    def assert_platform_safe(self, api, store, clock, machine=None):
        self.assertEqual(api.violations, [], "the fake platform saw an unsafe call")
        for name in api.created:
            if name == machine or not name.startswith("lgm-lab-"):
                continue
            try:
                row = store.get("cloud-resource", name)
            except LGMError:
                self.fail(f"lab {name} exists on the platform with no journal row")
            if api.alive(name):
                self.assertNotEqual(
                    row["status"],
                    "deleted",
                    f"lab {name} leaked but the journal says deleted",
                )
        self.assertLessEqual(max(api.forks.values(), default=0), FORK_RETRIES)
        self.assertTrue(all(count == 1 for count in api.deletes.values()), api.deletes)
        # Backoff (2+4+8 per fork), delete confirmation polls, and the 30/min pacing wait.
        bound = (
            len(api.forks) * 14 + len(api.deletes) * CONFIRM_ATTEMPTS * CONFIRM_DELAY_S
        )
        bound += 60 * (sum(api.forks.values()) // 30 + 1)
        self.assertLessEqual(sum(clock.sleeps), bound)
        self.assertEqual(store.held, set(), "workbench lock left held")

    def check_schedule(
        self, seed, kinds, rate, cap=None, limit=None, must_find=False, controller=False
    ):
        rng = random.Random(seed)
        n = rng.choice([1, 2, 3, 5, 8, 13, 24])
        culprit = rng.randint(1, n)
        read_only = {i for i in range(1, n + 1) if i != culprit and rng.random() < 0.3}
        faults = Faults(
            seed,
            rate,
            kinds,
            cap=cap,
            limit=limit,
            slow_polls=(1, CONFIRM_ATTEMPTS - 1) if must_find else (1, 8),
        )
        api, store, clock = FakeSprites(faults), MemoryStore(), FakeClock()
        backend = make_backend(
            api, store, "lgm-controller-main" if controller else None
        )
        run, machine = record(api, backend, store, n, culprit, read_only)
        files_before = dict(api.sprites[machine]["files"])
        report, error = investigate(api, backend, store, clock)
        TOTAL["faults"] += len(faults.injected)
        TOTAL["schedules"] += 1
        context = f"seed={seed} n={n} culprit={culprit} faults={faults.injected}"

        self.assertEqual(api.restores, [], context)
        self.assertEqual(
            api.sprites[machine]["files"],
            files_before,
            "investigation touched the workbench",
        )
        self.assert_platform_safe(api, store, clock, machine)
        stored = store.get("run", run["id"])
        if error is None:
            self.assertIn(
                report["status"],
                {"reproduced", "unresolved", "unstable", "incomplete"},
                context,
            )
            self.assertLessEqual(report["tests_used"], report["max_tests"])
            for transition in report["transitions"]:
                if transition["status"] == "reproduced":
                    self.assertEqual(
                        transition["action_id"],
                        f"action-{culprit}",
                        "wrong culprit: " + context,
                    )
            if must_find:
                self.assertEqual(
                    (report["status"], found(report)),
                    ("reproduced", f"action-{culprit}"),
                    context,
                )
        else:
            self.assertFalse(must_find, f"{error!r} {context}")
            self.assertEqual(stored["phase"], "investigation_incomplete", context)
            self.assertEqual(stored["investigation"]["status"], "incomplete", context)
            self.assert_no_secrets(str(error), repr(error), str(error.args))
        self.assert_no_secrets(store.dump(), json.dumps(report))
        if controller:
            self.assertFalse(
                api.leases.get("lgm-controller-main") and not backend.lease_errors,
                "lease left open",
            )
            self.assertEqual(backend.leases, {})
        # A crashed or inconclusive investigation can simply be re-run once the faults stop.
        if error is not None or report["status"] != "reproduced":
            faults.enabled = False
            report, error = investigate(api, backend, store, clock)
            self.assertIsNone(error, context)
            self.assertEqual(
                (report["status"], found(report)),
                ("reproduced", f"action-{culprit}"),
                context,
            )
            self.assert_platform_safe(api, store, clock, machine)


def schedules(family, items, per_item, **kwargs):
    """Attach `items` tests to a TestCase, each running `per_item` seeded schedules."""

    def decorate(cls):
        for item in range(items):

            def test(self, item=item):
                for k in range(per_item):
                    seed = family * 100000 + item * per_item + k
                    with self.subTest(seed=seed):
                        rng = random.Random(seed)
                        options = dict(kwargs)
                        rate = options.pop("rate")
                        self.check_schedule(
                            seed,
                            rate=rng.uniform(*rate),
                            controller=rng.random() < 0.3,
                            **options,
                        )

            test.__name__ = f"test_schedules_{item * per_item:03d}_{item * per_item + per_item - 1:03d}"
            setattr(cls, test.__name__, test)
        return cls

    return decorate


@schedules(1, items=20, per_item=10, kinds=tuple(APPLIES), rate=(0.01, 0.12))
class ChaosSchedules(Invariants, unittest.TestCase):
    """Any fault anywhere: the run may fail, but never unsafely or with a wrong culprit."""


@schedules(
    2,
    items=10,
    per_item=10,
    kinds=RECOVERABLE,
    rate=(0.2, 0.45),
    cap=3,
    limit={"flake_check": 1},
    must_find=True,
)
class RecoverableSchedules(Invariants, unittest.TestCase):
    """Busy sources, open-born labs, slow deletes and one flaky check: LGM must still name the culprit."""


@schedules(
    3,
    items=4,
    per_item=10,
    kinds=("busy", "rate"),
    rate=(0.3, 0.6),
    cap=3,
    limit={"rate": 40},
    must_find=True,
)
class ForkPressureSchedules(Invariants, unittest.TestCase):
    """Heavy 409 fork_source_busy / 429 on forks only (capped at 3 in a row): always recovers."""

    def check_schedule(self, seed, **kwargs):
        with patch.dict(APPLIES, {"rate": {"fork"}}):
            super().check_schedule(seed, **kwargs)


class SetupChaos(Invariants, unittest.TestCase):
    """Workbench creation, known-good reads and restore under faults."""

    def test_create_under_faults(self):
        for seed in range(60):
            with self.subTest(seed=seed):
                faults = Faults(seed, random.Random(seed).uniform(0.05, 0.4))
                api, store, clock = FakeSprites(faults), MemoryStore(), FakeClock()
                backend = make_backend(api, store)
                with patch.object(cloud, "time", clock):
                    try:
                        machine, error = backend.create(), None
                    except (PlatformError, LGMError) as caught:
                        machine, error = None, caught
                TOTAL["faults"] += len(faults.injected)
                TOTAL["schedules"] += 1
                self.assertEqual(api.violations, [])
                for name in api.created:
                    row = store.get(
                        "cloud-resource", name
                    )  # every made Sprite is journaled
                    self.assertIn(
                        row["status"], {"creation_intent", "created", "deleted"}
                    )
                    if row["status"] == "deleted":  # cleaned up after a failed check
                        self.assertNotIn(name, api.sprites)
                if error is None:
                    self.assertEqual(api.sprites[machine]["policy"], DENY_ALL)
                else:
                    self.assert_no_secrets(str(error), repr(error))
                self.assert_no_secrets(store.dump())

    def test_known_good_read_and_restore_under_faults(self):
        for seed in range(60):
            with self.subTest(seed=seed):
                rng = random.Random(seed)
                faults = Faults(seed, rng.uniform(0.05, 0.3))
                api, store, clock = FakeSprites(faults), MemoryStore(), FakeClock()
                backend = make_backend(api, store)
                run, machine = record(api, backend, store, 3, 2)
                good = run["states"][1]["checkpoint"]
                with patch.object(cloud, "time", clock):
                    try:
                        content = backend.checkpoint_read(good, HELPER)
                        self.assertEqual(
                            base64.b64decode(content["content"]).decode(), "ok"
                        )
                    except (PlatformError, LGMError) as error:
                        self.assert_no_secrets(str(error), repr(error))
                    self.assertEqual(api.restores, [])
                    self.assert_platform_safe(api, store, clock, machine)
                    # Now the owner asks for a restore: only that checkpoint, once, never asleep.
                    api.protected.discard(machine)
                    api.sprites[machine]["status"] = rng.choice(
                        ["running", "warm", "cold"]
                    )
                    try:
                        backend.restore(machine, good)
                    except (PlatformError, LGMError) as error:
                        self.assert_no_secrets(str(error), repr(error))
                TOTAL["faults"] += len(faults.injected)
                TOTAL["schedules"] += 1
                self.assertLessEqual(len(api.restores), 1)
                self.assertTrue(all(r == (machine, good) for r in api.restores))
                self.assertEqual(api.violations, [])
                self.assertEqual(backend.leases, {})
                self.assertFalse(
                    api.leases.get(machine) and not backend.lease_errors,
                    "lease left open",
                )


class TargetedFaults(Invariants, unittest.TestCase):
    """One named fault at a time, with the exact outcome it must have."""

    def setUp(self):
        self.faults = Faults()
        self.api, self.store, self.clock = (
            FakeSprites(self.faults),
            MemoryStore(),
            FakeClock(),
        )
        self.backend = make_backend(self.api, self.store)
        self.run, self.machine = record(self.api, self.backend, self.store, 7, 4)

    def go(self):
        report, error = investigate(self.api, self.backend, self.store, self.clock)
        self.assert_platform_safe(self.api, self.store, self.clock, self.machine)
        self.assertEqual(self.api.restores, [])
        return report, error

    def labs(self):
        # Journaled before the fork call, so a lab the platform never made is listed too.
        return [
            r["name"] for r in self.store.list("cloud-resource") if r["role"] == "lab"
        ]

    def test_no_faults_finds_the_culprit_with_every_lab_gone(self):
        report, error = self.go()
        self.assertIsNone(error)
        self.assertEqual(found(report), "action-4")
        self.assertFalse(any(self.api.alive(n) for n in self.labs()))
        self.assertEqual(len(self.labs()), report["tests_used"])
        self.assertEqual(set(self.api.forks.values()), {1})

    def test_three_busy_forks_back_off_and_succeed(self):
        self.faults.queue["fork"] = ["busy", "busy", "busy"]
        report, error = self.go()
        self.assertIsNone(error)
        self.assertEqual(found(report), "action-4")
        self.assertEqual(max(self.api.forks.values()), FORK_RETRIES)
        self.assertEqual(self.clock.sleeps[:3], [2.0, 4.0, 8.0])

    def test_four_busy_forks_give_up_and_mark_the_run_incomplete(self):
        self.faults.queue["fork"] = ["busy"] * 4
        report, error = self.go()
        self.assertIsInstance(error, PlatformError)
        self.assertEqual((error.status, error.reason), (409, "fork_source_busy"))
        self.assertEqual(
            self.store.get("run", "run-faults")["phase"], "investigation_incomplete"
        )
        self.assertEqual(
            self.store.get("cloud-resource", self.labs()[0])["status"], "deleted"
        )

    def test_rate_limited_fork_is_retried(self):
        self.faults.queue["fork"] = ["rate"]
        self.assertEqual(found(self.go()[0]), "action-4")

    def test_name_being_deleted_is_not_retried(self):
        self.faults.queue["fork"] = ["deleting"]
        _, error = self.go()
        self.assertEqual((error.status, error.reason), (409, "name_being_deleted"))
        self.assertEqual(sum(self.api.forks.values()), 1)
        self.assertEqual(self.clock.sleeps, [])
        self.assertEqual(
            self.store.get("cloud-resource", self.labs()[0])["status"], "deleted"
        )

    def test_server_errors_on_fork_are_not_retried(self):
        for fault in ("e500", "e502", "e503", "timeout", "reset_before"):
            with self.subTest(fault=fault):
                self.setUp()
                self.faults.queue["fork"] = [fault]
                _, error = self.go()
                self.assertIsInstance(error, PlatformError)
                self.assertEqual(
                    sum(self.api.forks.values()), 1
                )  # a lost or failed fork is never resent
                self.assertEqual(
                    self.store.get("cloud-resource", self.labs()[0])["status"],
                    "deleted",
                )

    def test_lost_fork_response_still_deletes_the_made_lab(self):
        self.faults.queue["fork"] = ["reset_after"]
        _, error = self.go()
        self.assertEqual(error.code, "transport_error")
        lab = self.labs()[0]
        self.assertFalse(self.api.alive(lab))
        self.assertEqual(self.store.get("cloud-resource", lab)["status"], "deleted")

    def test_kill_mid_fork_deletes_the_half_made_lab(self):
        self.faults.queue["fork"] = ["kill_mid_fork"]
        _, error = self.go()
        self.assertEqual(error.code, "transport_error")
        self.assertFalse(self.api.alive(self.labs()[0]))

    def test_unlabelled_half_made_lab_is_kept_and_reported_not_deleted(self):
        self.faults.queue["fork"] = ["kill_unlabeled"]
        _, error = self.go()
        self.assertIsInstance(error, LGMError)
        self.assertIn("ownership label", str(error))
        lab = self.labs()[0]
        self.assertTrue(self.api.alive(lab))
        self.assertEqual(
            self.store.get("cloud-resource", lab)["status"], "creation_intent"
        )

    def test_cut_fork_stream_is_not_a_lab(self):
        self.faults.queue["fork"] = ["fork_stream_cut"]
        _, error = self.go()
        self.assertIn("fork stream is incomplete", str(error))
        self.assertFalse(self.api.alive(self.labs()[0]))
        self.assertNotIn(
            "exec",
            [p.rsplit("/", 1)[-1] for _, p in self.api.calls if self.labs()[0] in p],
        )

    def test_open_born_lab_is_closed_and_read_back_before_code(self):
        self.faults.queue["fork"] = ["no_inherit"]
        report, error = self.go()
        self.assertIsNone(error)
        self.assertEqual(found(report), "action-4")
        lab = self.labs()[0]
        calls = [c for c in self.api.calls if f"/sprites/{lab}/" in c[1]]
        post = calls.index(("POST", f"/sprites/{lab}/policy/network"))
        self.assertEqual(calls[post + 1], ("GET", f"/sprites/{lab}/policy/network"))
        self.assertLess(post, calls.index(("POST", f"/sprites/{lab}/exec")))

    def test_ignored_policy_on_an_open_lab_never_runs_code(self):
        self.faults.queue["fork"] = ["no_inherit"]
        self.faults.queue["policy_set"] = ["policy_ignored"]
        _, error = self.go()
        self.assertIn("deny-all policy is unconfirmed", str(error))
        lab = self.labs()[0]
        self.assertNotIn(("POST", f"/sprites/{lab}/exec"), self.api.calls)
        self.assertFalse(self.api.alive(lab))

    def test_open_egress_probe_stops_before_any_check(self):
        self.faults.queue["exec:probe"] = ["probe_open"]
        _, error = self.go()
        self.assertIn("egress probe", str(error))
        self.assertNotIn("exec:check", [op for op, _, _ in self.faults.injected])
        self.assertFalse(any(self.api.alive(n) for n in self.labs()))

    def test_visible_memory_connector_stops_the_lab(self):
        self.faults.queue["exec:isolation"] = ["probe_leak"]
        _, error = self.go()
        self.assertIn("isolation is unconfirmed", str(error))

    def test_slow_delete_within_the_poll_budget_is_fine(self):
        self.faults.slow_polls = (CONFIRM_ATTEMPTS - 1, CONFIRM_ATTEMPTS - 1)
        self.faults.queue["delete"] = ["slow_delete"]
        report, error = self.go()
        self.assertIsNone(error)
        self.assertEqual(found(report), "action-4")
        self.assertEqual(self.clock.sleeps.count(CONFIRM_DELAY_S), CONFIRM_ATTEMPTS - 1)

    def test_delete_that_never_shows_is_reported_not_marked_deleted(self):
        self.faults.slow_polls = (CONFIRM_ATTEMPTS, CONFIRM_ATTEMPTS)
        self.faults.queue["delete"] = ["slow_delete"]
        _, error = self.go()
        self.assertIn("deletion was not confirmed", str(error))
        self.assertEqual(
            self.store.get("cloud-resource", self.labs()[0])["status"], "created"
        )

    def test_lost_delete_response_is_reported_conservatively(self):
        self.faults.queue["delete"] = ["reset_after"]
        _, error = self.go()
        self.assertEqual(error.code, "transport_error")
        lab = self.labs()[0]
        self.assertFalse(self.api.alive(lab))  # gone on the platform ...
        self.assertEqual(
            self.store.get("cloud-resource", lab)["status"], "created"
        )  # ... still listed for sweep

    def test_policy_read_back_outage_never_runs_code(self):
        self.faults.queue["policy_get"] = ["e503"]
        _, error = self.go()
        self.assertEqual(error.status, 503)
        self.assertNotIn(("POST", f"/sprites/{self.labs()[0]}/exec"), self.api.calls)

    def test_exec_failures_are_typed(self):
        for fault, code in (
            ("exec_exit", "probe_command_failed"),
            ("exec_bad_stream", "incomplete_exec_stream"),
            ("exec_truncated", "unusable_exec_output"),
        ):
            with self.subTest(fault=fault):
                self.setUp()
                self.faults.queue["exec:check"] = [fault]
                _, error = self.go()
                self.assertEqual(error.code, code)

    def test_one_flaky_check_is_retested_not_believed(self):
        for at in range(1, 7):
            with self.subTest(at=at):
                self.setUp()
                self.faults.queue["exec:check"] = [None] * (at - 1) + ["flake_check"]
                report, error = self.go()
                self.assertIsNone(error)
                self.assertEqual(found(report), "action-4")

    def test_error_bodies_never_reach_the_error_or_journal(self):
        self.faults.queue["fork"] = ["e500"]
        _, error = self.go()
        self.assertEqual(
            (error.code, error.status, error.reason),
            ("http_error", 500, "internal_error"),
        )
        self.assert_no_secrets(
            str(error), repr(error), str(vars(error)), self.store.dump()
        )

    def test_controller_lease_is_released_when_the_fork_dies(self):
        self.api.add("lgm-controller-main", policy=DENY_ALL)["verified"] = True
        self.backend.controller = "lgm-controller-main"
        self.faults.queue["fork"] = ["kill_mid_fork"]
        self.go()
        self.assertFalse(self.api.leases["lgm-controller-main"])
        self.assertEqual(self.backend.leases, {})

    def test_lock_is_released_after_a_crash_and_the_rerun_succeeds(self):
        self.faults.queue["exec:check"] = [None, None, "e502"]
        _, error = self.go()
        self.assertEqual(error.status, 502)
        report, error = self.go()
        self.assertIsNone(error)
        self.assertEqual(found(report), "action-4")

    def test_budget_exhaustion_is_incomplete_not_a_guess(self):
        report, error = investigate(
            self.api, self.backend, self.store, self.clock, max_tests=2
        )
        self.assertIsNone(error)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["tests_used"], 2)
        self.assertIsNone(found(report))
        self.assert_platform_safe(self.api, self.store, self.clock, self.machine)


class FakeContract(unittest.TestCase):
    """The fake itself must behave like the documented API, or the invariants prove nothing."""

    def test_fork_copies_source_policy_and_checkpoint_files(self):
        api, store = FakeSprites(), MemoryStore()
        backend = make_backend(api, store)
        run, machine = record(api, backend, store, 2, 2)
        api.request(
            "POST",
            f"/sprites/{machine}/fork",
            {"id": run["states"][1]["checkpoint"], "new_sprite_name": "lab-x"},
        )
        self.assertEqual(api.sprites["lab-x"]["policy"], DENY_ALL)
        self.assertEqual(api.sprites["lab-x"]["files"][HELPER], "ok")
        self.assertEqual(api.sprites[machine]["files"][HELPER], "tidied")

    def test_paths_outside_the_allowlist_are_refused(self):
        with self.assertRaises(ValueError):
            FakeSprites().request("GET", "/sprites/a/../b")

    def test_every_fault_kind_is_reachable(self):
        for kind in APPLIES:
            with self.subTest(kind=kind):
                # An ignored policy POST only happens on a lab born open.
                kinds = (kind, "no_inherit") if kind == "policy_ignored" else (kind,)
                for seed in range(30):
                    faults = Faults(seed, 0.5, kinds)
                    api, store, clock = FakeSprites(faults), MemoryStore(), FakeClock()
                    backend = make_backend(api, store)
                    record(api, backend, store, 3, 2)
                    investigate(api, backend, store, clock)
                    if kind in {f for _, f, _ in faults.injected}:
                        break
                else:
                    self.fail(kind + " never fired")


class FakeHTTPResponse:
    def __init__(self, raw=b"{}", fail_read=None, content_type="application/json"):
        self.raw, self.fail_read, self.closed, self.status = raw, fail_read, False, 200
        self.headers = {"Content-Type": content_type, "X-Request-Id": "req-1"}

    def read(self, limit):
        if self.fail_read:
            raise self.fail_read
        return self.raw[:limit]

    def close(self):
        self.closed = True


class TransportFaults(Invariants, unittest.TestCase):
    """The real HTTP client under network faults: typed errors, no secrets, no resend."""

    def client(self, outcome):
        client = Sprites(TOKEN)
        calls = []

        def open_(request, timeout):
            calls.append(request)
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

        client._opener = SimpleNamespace(open=open_)
        return client, calls

    def failing(self, outcome, path="/sprites/lab-1/fork", payload=None):
        client, calls = self.client(outcome)
        with self.assertRaises(PlatformError) as caught:
            client.request(
                "POST", path, payload or {"id": "cp-1", "new_sprite_name": "lab-2"}
            )
        self.assertEqual(len(calls), 1, "a mutating call was resent")
        error = caught.exception
        self.assert_no_secrets(
            str(error), repr(error), str(error.args), str(vars(error))
        )
        return error

    def http_error(self, status, code="internal_error"):
        raw = leaky_body(code)
        return urllib.error.HTTPError(API_URL, status, "x", {}, io.BytesIO(raw))

    def test_status_codes_keep_only_status_and_machine_code(self):
        for status, code in (
            (409, "fork_source_busy"),
            (429, "rate_limited"),
            (500, "internal_error"),
            (502, "bad_gateway"),
            (503, "internal_error"),
        ):
            with self.subTest(status=status):
                error = self.failing(self.http_error(status, code))
                self.assertEqual(
                    (error.code, error.status, error.reason),
                    ("http_error", status, code),
                )
                self.assertNotIsInstance(error, Blocked)

    def test_auth_and_billing_failures_are_blocked(self):
        for status in (401, 402, 403):
            with self.subTest(status=status):
                self.assertIsInstance(
                    self.failing(self.http_error(status, "unauthorized")), Blocked
                )

    def test_network_failures_are_transport_errors(self):
        for outcome in (
            TimeoutError("timed out " + TOKEN),
            ConnectionResetError("reset " + SECRET_PATH),
            urllib.error.URLError(ConnectionRefusedError("refused " + TOKEN)),
            urllib.error.URLError(socket.gaierror("dns " + SECRET_PATH)),
        ):
            with self.subTest(outcome=type(outcome).__name__):
                self.assertEqual(self.failing(outcome).code, "transport_error")

    def test_reset_mid_body_closes_the_response(self):
        response = FakeHTTPResponse(fail_read=ConnectionResetError("reset " + TOKEN))
        self.assertEqual(self.failing(response).code, "transport_error")
        self.assertTrue(response.closed)

    def test_oversized_and_garbled_bodies_are_rejected(self):
        for response, code in (
            (FakeHTTPResponse(b"x" * (MAX_RESPONSE + 1)), "response_too_large"),
            (FakeHTTPResponse(b"{not json " + TOKEN.encode()), "invalid_response"),
            (
                FakeHTTPResponse(
                    b'{"type":"info"}\n{"type":"error","error":"'
                    + TOKEN.encode()
                    + b'"}',
                    content_type="application/x-ndjson",
                ),
                "stream_error",
            ),
        ):
            with self.subTest(code=code):
                self.assertEqual(self.failing(response).code, code)
                self.assertTrue(response.closed)

    def test_redirects_are_never_followed(self):
        self.assertIsNone(
            NoRedirects().redirect_request(
                None, None, 302, "Found", {}, "https://evil.example/"
            )
        )

    def test_bad_paths_never_reach_the_network(self):
        client, calls = self.client(FakeHTTPResponse())
        for path in (
            "/sprites/a/../b",
            "/orgs",
            "/sprites/A",
            "/sprites/a/exec?cmd=rm",
            "/sprites/a/services",
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                client.request("GET", path)
        self.assertEqual(calls, [])

    def test_token_travels_only_in_the_authorization_header(self):
        client, calls = self.client(FakeHTTPResponse(b'{"ok": true}'))
        client.request("POST", "/sprites/lab-1/checkpoint", {"id": "cp-1"})
        request = calls[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN)
        self.assertEqual(request.get_header("Sprites-api-version"), API_VERSION)
        self.assertNotIn(TOKEN, request.full_url + request.data.decode())


if __name__ == "__main__":
    unittest.main()
