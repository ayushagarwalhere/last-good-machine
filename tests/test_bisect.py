"""True bisect over recorded states, against an in-memory fake backend (no labs, no API)."""

import itertools
import math
import random
import unittest
from contextlib import contextmanager

from lgm.controller import Controller


class FakeStore:
    def __init__(self):
        self.rows = {}

    def put(self, kind, key, value):
        self.rows[kind, key] = value

    def get(self, kind, key):
        return self.rows[kind, key]

    def event(self, run_id, kind, body):
        pass

    @contextmanager
    def lock(self, name):
        yield


class FakeBackend:
    """State i is broken from `culprit` on; replaying the culprit action breaks a lab.

    `flake_at` makes that one check call (1-based) fail with an odd symptom; with
    `flake_like_regression` the flake looks exactly like the real failure."""

    kind = "fake"

    def __init__(self, culprit, flake_at=None, flake_like_regression=False):
        self.culprit, self.flake_at = culprit, flake_at
        self.flake_like_regression = flake_like_regression
        self.labs, self.calls, self.forks = {}, 0, 0

    @contextmanager
    def fork(self, checkpoint):
        self.forks += 1
        lab = "lab-%d" % self.forks
        self.labs[lab] = int(checkpoint.split("-")[1]) >= self.culprit
        yield lab, {"kind": "fake"}
        del self.labs[lab]

    def perform(self, lab, action):
        if action.get("breaks"):
            self.labs[lab] = True
        return {"exit_status": 0}

    def check(self, machine, spec):
        self.calls += 1
        broken = self.labs.get(machine, True)
        stdout = "report missing" if broken else "report:42"
        if self.calls == self.flake_at:
            broken = True
            stdout = "report missing" if self.flake_like_regression else "timeout"
        case = {"name": "b", "passed": not broken, "exit_status": int(broken), "stdout": stdout, "stderr": ""}
        return {"passed": not broken, "cases": [case]}


def recorded_run(n, culprit, read_only=()):
    """A regression run with n post-baseline states; action `culprit` (1-based) breaks B."""
    actions, states = [], [{"checkpoint": "cp-0", "action_id": None, "label": "Baseline"}]
    for i in range(1, n + 1):
        quiet = i in read_only and i != culprit
        action = {
            "id": "action-%d" % i,
            "number": i,
            "input": {"kind": "run_tests"} if quiet else {"kind": "write_file", "path": "f%d" % i, "breaks": i == culprit},
            "write_set": [] if quiet else ["f%d" % i],
            "status": "complete",
        }
        actions.append(action)
        states.append({"checkpoint": "cp-%d" % i, "action_id": action["id"], "label": "Action %d" % i})
    broken = {"name": "b", "passed": False, "exit_status": 1, "stdout": "report missing", "stderr": ""}
    return {
        "id": "run-bisect",
        "backend": "fake",
        "machine": "workbench",
        "phase": "regression",
        "contracts": {"a": {"id": "contract-a"}, "b": {"id": "contract-b"}},
        "states": states,
        "actions": actions,
        "final_checks": {"b": {"passed": False, "cases": [broken]}},
    }


def investigate(n, culprit, read_only=(), **flake):
    store, backend = FakeStore(), FakeBackend(culprit, **flake)
    run = recorded_run(n, culprit, read_only)
    store.put("run", run["id"], run)
    report = Controller(store, backend, None).investigate(run["id"], max_tests=128)
    found = next((t["action_id"] for t in report["transitions"] if t["status"] == "reproduced"), None)
    return report, found, backend


class BisectTests(unittest.TestCase):
    def test_seven_actions_take_six_labs(self):
        report, found, backend = investigate(7, 4)
        self.assertEqual((report["status"], found), ("reproduced", "action-4"))
        self.assertEqual(report["tests_used"], 6)
        self.assertEqual(backend.forks, 6)

    def test_probe_order_and_observations_are_recorded(self):
        report, _, _ = investigate(7, 4)
        probes = report["probes"]
        self.assertEqual([p["order"] for p in probes], list(range(1, len(probes) + 1)))
        self.assertEqual([p["role"] for p in probes][-3:], ["confirm_good", "confirm_bad", "replay"])
        self.assertTrue(all(p["index"] not in (0, 7) for p in probes if p["role"] == "bisect"))
        indexes = [o["index"] for o in report["observed"]]
        self.assertEqual(indexes, sorted(set(indexes)))
        for o in report["observed"]:
            self.assertEqual(o["check"]["passed"], o["index"] < 4)
            self.assertTrue(o["order"])
        transition = report["transitions"][0]
        self.assertEqual((transition["before"], transition["after"]), ("cp-3", "cp-4"))

    def test_read_only_states_are_never_probed(self):
        report, found, _ = investigate(9, 6, read_only={1, 2, 3, 5, 7, 8})
        self.assertEqual(found, "action-6")
        probed = {p["index"] for p in report["probes"]}
        self.assertFalse(probed & {1, 2, 3, 5, 7, 8})

    def test_flake_shaped_like_the_regression_is_still_caught(self):
        for flake_at in range(1, 8):
            with self.subTest(flake_at=flake_at):
                report, found, _ = investigate(24, 17, flake_at=flake_at, flake_like_regression=True)
                self.assertEqual(found, "action-17")

    def test_lab_that_never_reproduces_the_failure_is_unstable(self):
        store, backend = FakeStore(), FakeBackend(culprit=10**6)  # every lab passes
        run = recorded_run(7, 3)
        store.put("run", run["id"], run)
        report = Controller(store, backend, None).investigate(run["id"])
        self.assertEqual(report["status"], "unstable")

    def test_replay_miss_falls_back_to_linear_inside_the_interval(self):
        # The pre-filter skipped a quiet-looking state that actually broke B.
        store, backend = FakeStore(), FakeBackend(culprit=3)
        run = recorded_run(5, 4, read_only={3})
        run["actions"][2]["input"] = {"kind": "run_tests", "breaks": True}
        run["actions"][3]["input"]["breaks"] = False
        store.put("run", run["id"], run)
        report = Controller(store, backend, None).investigate(run["id"])
        self.assertIn("linear", [p["role"] for p in report["probes"]])
        self.assertEqual(report["transitions"][0]["before"], "cp-2")
        self.assertEqual(report["transitions"][0]["after"], "cp-3")


class BisectPropertyTests(unittest.TestCase):
    def test_random_breaks_read_only_actions_and_one_flake(self):
        rng = random.Random(20261231)
        for n, trial in itertools.product((1, 2, 3, 7, 24, 50), range(40)):
            culprit = rng.randint(1, n)
            read_only = {i for i in range(1, n + 1) if rng.random() < 0.3}
            bound = math.ceil(math.log2(n)) + 4
            flake_at = rng.choice([None, rng.randint(1, bound)])
            with self.subTest(n=n, culprit=culprit, flake_at=flake_at, read_only=sorted(read_only)):
                report, found, backend = investigate(n, culprit, read_only, flake_at=flake_at)
                self.assertEqual(found, "action-%d" % culprit)
                self.assertEqual(report["status"], "reproduced")
                self.assertLessEqual(report["tests_used"], bound)
                self.assertEqual(backend.forks, report["tests_used"])


if __name__ == "__main__":
    unittest.main()
