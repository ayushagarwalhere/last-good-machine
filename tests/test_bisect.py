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
        lab = f"lab-{self.forks}"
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
        case = {
            "name": "b",
            "passed": not broken,
            "exit_status": int(broken),
            "stdout": stdout,
            "stderr": "",
        }
        return {"passed": not broken, "cases": [case]}


def recorded_run(n, culprit, read_only=()):
    """A regression run with n post-baseline states; action `culprit` (1-based) breaks B."""
    actions, states = (
        [],
        [{"checkpoint": "cp-0", "action_id": None, "label": "Baseline"}],
    )
    for i in range(1, n + 1):
        quiet = i in read_only and i != culprit
        action = {
            "id": f"action-{i}",
            "number": i,
            "input": {"kind": "run_tests"}
            if quiet
            else {"kind": "write_file", "path": f"f{i}", "breaks": i == culprit},
            "write_set": [] if quiet else [f"f{i}"],
            "status": "complete",
        }
        actions.append(action)
        states.append(
            {"checkpoint": f"cp-{i}", "action_id": action["id"], "label": f"Action {i}"}
        )
    broken = {
        "name": "b",
        "passed": False,
        "exit_status": 1,
        "stdout": "report missing",
        "stderr": "",
    }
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
    found = next(
        (t["action_id"] for t in report["transitions"] if t["status"] == "reproduced"),
        None,
    )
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
        self.assertEqual(
            [p["role"] for p in probes][-3:], ["confirm_good", "confirm_bad", "replay"]
        )
        self.assertTrue(
            all(p["index"] not in (0, 7) for p in probes if p["role"] == "bisect")
        )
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
                report, found, _ = investigate(
                    24, 17, flake_at=flake_at, flake_like_regression=True
                )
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
            with self.subTest(
                n=n, culprit=culprit, flake_at=flake_at, read_only=sorted(read_only)
            ):
                report, found, backend = investigate(
                    n, culprit, read_only, flake_at=flake_at
                )
                self.assertEqual(found, f"action-{culprit}")
                self.assertEqual(report["status"], "reproduced")
                self.assertLessEqual(report["tests_used"], bound)
                self.assertEqual(backend.forks, report["tests_used"])


class OddStates(FakeBackend):
    """States in `odd` always fail with a non-regression symptom (a lab that times out there)."""

    def __init__(self, culprit, odd):
        super().__init__(culprit)
        self.odd = odd

    @contextmanager
    def fork(self, checkpoint):
        with super().fork(checkpoint) as (lab, isolation):
            self.at = int(checkpoint.split("-")[1])
            yield lab, isolation

    def check(self, machine, spec):
        result = super().check(machine, spec)
        if self.at in self.odd and result["passed"]:
            case = dict(
                result["cases"][0], passed=False, exit_status=124, stdout="timeout"
            )
            return {"passed": False, "cases": [case]}
        return result


def run_with(backend, n, culprit, read_only=(), **budget):
    store, run = FakeStore(), recorded_run(n, culprit, read_only)
    store.put("run", run["id"], run)
    report = Controller(store, backend, None).investigate(run["id"], **budget)
    found = next(
        (t["action_id"] for t in report["transitions"] if t["status"] == "reproduced"),
        None,
    )
    return report, found


class BisectSafetyProperties(unittest.TestCase):
    """Whatever the budget or the lab does, a named culprit is the true one."""

    def test_every_budget_gives_the_culprit_or_incomplete(self):
        rng = random.Random(1231)
        for trial in range(40):
            n = rng.choice((2, 5, 13, 40))
            culprit = rng.randint(1, n)
            for max_tests in range(1, math.ceil(math.log2(n)) + 6):
                with self.subTest(n=n, culprit=culprit, max_tests=max_tests):
                    report, found = run_with(
                        FakeBackend(culprit), n, culprit, max_tests=max_tests
                    )
                    self.assertLessEqual(report["tests_used"], max_tests)
                    self.assertIn(report["status"], {"reproduced", "incomplete"})
                    if report["status"] == "reproduced":
                        self.assertEqual(found, f"action-{culprit}")
                    else:
                        self.assertIsNone(found)
                        self.assertIn("Budget", report["reason"])

    def test_persistently_odd_states_never_yield_a_wrong_culprit(self):
        rng = random.Random(4242)
        for trial in range(150):
            n = rng.choice((3, 7, 24))
            culprit = rng.randint(1, n)
            odd = {i for i in range(0, n + 1) if rng.random() < 0.25}
            with self.subTest(n=n, culprit=culprit, odd=sorted(odd)):
                report, found = run_with(
                    OddStates(culprit, odd), n, culprit, max_tests=128
                )
                self.assertIn(found, {None, f"action-{culprit}"})
                if found is None:
                    self.assertNotEqual(report["status"], "reproduced")

    def test_same_run_same_probes(self):
        first, _ = run_with(FakeBackend(9), 24, 9)
        second, _ = run_with(FakeBackend(9), 24, 9)
        strip = lambda report: [
            (p["index"], p["role"], p["passed"]) for p in report["probes"]
        ]  # noqa: E731
        self.assertEqual(strip(first), strip(second))

    def test_culprit_at_either_end(self):
        for n in (1, 2, 9, 64):
            for culprit in {1, n}:
                with self.subTest(n=n, culprit=culprit):
                    self.assertEqual(
                        run_with(FakeBackend(culprit), n, culprit)[1],
                        f"action-{culprit}",
                    )

    def test_all_read_only_but_the_culprit_takes_one_bisect_free_path(self):
        n, culprit = 30, 17
        report, found = run_with(
            FakeBackend(culprit), n, culprit, read_only=set(range(1, n + 1))
        )
        self.assertEqual(found, "action-17")
        self.assertEqual(
            {p["role"] for p in report["probes"]} & {"bisect", "linear"}, set()
        )

    def test_budget_arguments_are_validated(self):
        for budget in (
            {"max_tests": 0},
            {"max_tests": 129},
            {"max_tests": 2.5},
            {"seconds": 0},
            {"seconds": 601},
        ):
            with self.subTest(budget=budget):
                with self.assertRaises(Exception) as caught:
                    run_with(FakeBackend(1), 3, 1, **budget)
                self.assertIn("budget", str(caught.exception).lower())


if __name__ == "__main__":
    unittest.main()
