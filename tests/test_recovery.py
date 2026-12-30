"""Recovery invariants, plus a real local fixture run. No cloud claims."""

import base64
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lgm import fixture
from lgm.app import Application
from lgm.common import LGMError, bounded_path
from lgm.guards import assess
from lgm.integrations import Retrieval
from lgm.questions import answer


class FullFixtureTests(unittest.TestCase):
    def test_two_projects_two_checks_and_fresh_memory(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Application(Path(directory))
            run = app.sample(use_venvs=True, full=True)
            self.assertEqual(run["phase"], "repaired")
            self.assertEqual(run["evidence_kind"], "scripted-local-fixture")
            self.assertEqual(run["actions"][0]["input"]["kind"], "read_file")
            self.assertNotIn("checkpoint", run["actions"][0])
            self.assertEqual(run["actions"][2]["result"]["exit_status"], 1)
            self.assertIn("checkpoint", run["actions"][2])
            self.assertEqual(run["investigation"]["status"], "reproduced")
            self.assertEqual(run["proposals"][0]["status"], "rejected")
            self.assertFalse(run["proposals"][0]["checks"]["a"]["passed"])
            self.assertTrue(run["proposals"][0]["checks"]["b"]["passed"])
            self.assertEqual(
                run["application"]["verification"]["changed_files"],
                [".local/bin/lgm-report"],
            )
            self.assertTrue(run["application"]["verification"]["sources_intact"])
            self.assertEqual(
                len(run["application"]["verification"]["checks"]["a"]["cases"]), 5
            )
            self.assertTrue(app.backend.read(run["machine"], "project-a/NOTES.md"))
            self.assertEqual(
                app.backend.read(run["machine"], ".local/bin/lgm-report")["mode"], 0o755
            )
            self.assertNotEqual(
                app.backend.environment("project-a"),
                app.backend.environment("project-b"),
            )
            fresh = Application(Path(directory))
            self.assertEqual(
                fresh.try_guard("rm .local/bin/lgm-report")["decision"], "block"
            )
            fresh.memory.disable(run["incident"]["id"])
            self.assertEqual(fresh.memory.cached()["guards"][0]["status"], "active")
            self.assertEqual(
                fresh.try_guard("rm .local/bin/lgm-report")["decision"], "allow"
            )
            with self.assertRaises(LGMError):
                fresh.controller.retry_memory(run["id"])


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = Application(Path(self.temp.name))
        contracts = fixture.contracts(False)
        for spec in contracts.values():
            spec["cases"] = spec["cases"][:1]
        self.contracts = contracts
        self.patcher = patch(
            "lgm.app.fixture.contracts", side_effect=lambda *_: copy.deepcopy(contracts)
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def investigated(self):
        run = self.app.sample(False)
        report = self.app.controller.investigate(run["id"])
        self.assertEqual(report["status"], "reproduced")
        return self.app.store.get("run", run["id"])

    def test_investigation_budget_retains_partial_evidence(self):
        run = self.app.sample(False)
        report = self.app.controller.investigate(run["id"], max_tests=1)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(len(report["observed"]), 1)
        with self.assertRaises(LGMError):
            self.app.propose(run["id"])

    def test_last_good_rewind_is_tested_and_loses_later_upgrade(self):
        self.patcher.stop()  # full A cases: the later step adds the precision check
        self.addCleanup(self.patcher.start)  # cleanups run LIFO, so stop() still pairs
        run = self.app.sample(False)
        self.app.controller.investigate(run["id"])
        rewind = self.app.controller.preview_rewind(run["id"], "last_good")
        self.assertEqual(rewind["status"], "rejected")
        self.assertTrue(rewind["checks"]["b"]["passed"])
        self.assertEqual(
            [c["name"] for c in rewind["checks"]["a"]["cases"] if not c["passed"]],
            ["reject excess precision"],
        )
        self.assertEqual([a["number"] for a in rewind["lost_actions"]], [5, 6])
        self.assertNotIn(".local/bin/lgm-report", rewind["lost_paths"])
        with self.assertRaises(LGMError):
            self.app.controller.preview_rewind(run["id"], "last_good")
        # Rewinds do not use up the three-proposal repair budget.
        self.assertEqual(self.app.propose(run["id"])["status"], "verified")

    def test_rewind_that_keeps_everything_is_not_rejected(self):
        run = self.app.seed_sample(False)
        c = self.app.controller
        c.act(
            run["id"],
            {"kind": "write_file", "path": "project-a/app.py", "content": fixture.A_V2},
        )
        c.act(run["id"], {"kind": "delete_file", "path": ".local/bin/lgm-report"})
        c.finish(run["id"])
        c.investigate(run["id"])
        rewind = c.preview_rewind(run["id"], "last_good")
        self.assertEqual((rewind["status"], rewind["lost_actions"]), ("viable", []))

    def test_changed_workbench_invalidates_verified_proposal(self):
        run = self.investigated()
        proposal = self.app.propose(run["id"])
        self.assertEqual(proposal["status"], "verified")
        self.app.backend.perform(
            run["machine"],
            {
                "kind": "write_file",
                "path": "project-a/new.txt",
                "content": "external edit",
            },
        )
        with self.assertRaises(LGMError):
            self.app.controller.apply(run["id"], proposal["id"])
        current = self.app.store.get("run", run["id"])
        self.assertEqual(current["proposals"][0]["status"], "invalidated")
        self.assertEqual(self.app.authority.list(), [])

    def test_undeclared_write_rejects_repair(self):
        run = self.investigated()
        original = self.app.controller.apply_material

        def extra_write(machine, material):
            original(machine, material)
            self.app.backend.perform(
                machine,
                {
                    "kind": "write_file",
                    "path": "unexpected.txt",
                    "content": "not declared",
                },
            )

        with patch.object(
            self.app.controller, "apply_material", side_effect=extra_write
        ):
            proposal = self.app.propose(run["id"])
        self.assertEqual(proposal["status"], "rejected")
        self.assertEqual(
            self.app.backend.manifest(run["machine"]), run["final_manifest"]
        )

    def test_failed_application_restores_fresh_checkpoint(self):
        run = self.investigated()
        proposal = self.app.propose(run["id"])
        original = self.app.controller.repaired_checks

        def fail_after_write(r, machine, material, phase):
            result = original(r, machine, material, phase)
            if phase == "application":
                result["passed"] = False
            return result

        with patch.object(
            self.app.controller, "repaired_checks", side_effect=fail_after_write
        ):
            with self.assertRaises(LGMError):
                self.app.controller.apply(run["id"], proposal["id"])
        current = self.app.store.get("run", run["id"])
        self.assertEqual(current["application"]["rollback"], "restored")
        self.assertEqual(
            self.app.backend.manifest(run["machine"]), run["final_manifest"]
        )
        self.assertEqual(self.app.authority.list(), [])

    def test_failed_rollback_keeps_workbench_frozen(self):
        run = self.investigated()
        proposal = self.app.propose(run["id"])
        with (
            patch.object(
                self.app.controller,
                "repaired_checks",
                side_effect=LGMError("application failed"),
            ),
            patch.object(
                self.app.backend, "restore", side_effect=LGMError("restore failed")
            ),
        ):
            with self.assertRaises(LGMError):
                self.app.controller.apply(run["id"], proposal["id"])
        current = self.app.store.get("run", run["id"])
        self.assertEqual(current["phase"], "recovery_locked")
        with self.assertRaises(LGMError):
            self.app.controller.act(run["id"], {"kind": "execute", "command": "true"})

    def test_interrupted_checkpoint_marks_action_incomplete(self):
        run = self.app.seed_sample(False)
        with patch.object(
            self.app.backend,
            "checkpoint",
            side_effect=LGMError("checkpoint interrupted"),
        ):
            with self.assertRaises(LGMError):
                self.app.controller.act(
                    run["id"],
                    {
                        "kind": "write_file",
                        "path": "project-a/app.py",
                        "content": fixture.A_V2,
                    },
                )
        current = self.app.store.get("run", run["id"])
        self.assertEqual(current["phase"], "incomplete")
        self.assertEqual(current["actions"][0]["status"], "incomplete")
        self.assertTrue(self.app.store.events(run["id"]))

    def test_refused_read_keeps_the_run_recording(self):
        run = self.app.seed_sample(False)
        with patch.object(
            self.app.backend, "read", side_effect=LGMError("outside scope")
        ):
            record = self.app.controller.act(
                run["id"], {"kind": "read_file", "path": "README.md"}
            )
        self.assertEqual(record["status"], "complete")
        self.assertEqual(record["result"]["exit_status"], 1)
        self.assertEqual(self.app.store.get("run", run["id"])["phase"], "recording")

    def test_action_limit_includes_dedicated_reads(self):
        run = self.app.seed_sample(False)
        for _ in range(24):
            self.app.controller.act(
                run["id"], {"kind": "read_file", "path": "project-a/app.py"}
            )
        with self.assertRaises(LGMError):
            self.app.controller.act(
                run["id"], {"kind": "read_file", "path": "project-a/app.py"}
            )
        self.assertEqual(len(self.app.store.get("run", run["id"])["states"]), 1)

    def test_same_workbench_cannot_start_a_concurrent_run(self):
        run = self.app.seed_sample(False)
        with self.assertRaisesRegex(LGMError, "active or incomplete"):
            self.app.controller.start(
                run["machine"],
                self.contracts,
                ["project-a/app.py"],
                [".local/bin/lgm-report"],
                "Another run",
                "test-fixture",
            )

    def test_prior_experience_is_reverified_and_never_auto_applied(self):
        first = self.app.sample(False, full=True)
        second = self.app.seed_sample(False)
        c = self.app.controller
        c.act(
            second["id"],
            {"kind": "write_file", "path": "project-a/app.py", "content": fixture.A_V2},
        )
        c.act(
            second["id"],
            {"kind": "delete_file", "path": ".local/bin/lgm-report"},
            override_reason="Explicit operator reproduction of the sample regression",
        )
        c.finish(second["id"])
        c.investigate(second["id"])
        proposal = self.app.reuse(second["id"], first["incident"]["id"])
        self.assertEqual(proposal["status"], "verified")
        self.assertIsNone(
            self.app.backend.read(second["machine"], ".local/bin/lgm-report")
        )
        self.assertEqual(
            self.app.store.get("run", second["id"])["phase"], "awaiting_approval"
        )
        self.app.memory.disable(first["incident"]["id"])
        with self.assertRaises(LGMError):
            self.app.reuse(second["id"], first["incident"]["id"])

    def test_multiple_regression_intervals_do_not_require_monotonic_failure(self):
        run = self.app.seed_sample(False)
        c = self.app.controller
        for action in [
            {"kind": "write_file", "path": "project-a/app.py", "content": fixture.A_V2},
            {"kind": "delete_file", "path": ".local/bin/lgm-report"},
            {
                "kind": "write_file",
                "path": ".local/bin/lgm-report",
                "content": fixture.HELPER,
                "mode": 0o755,
            },
            {"kind": "delete_file", "path": ".local/bin/lgm-report"},
        ]:
            c.act(run["id"], action)
        c.finish(run["id"])
        report = c.investigate(run["id"])
        # Bisect lands on one real pass-to-fail boundary (action 2), not every interval.
        self.assertEqual(
            [(o["index"], o["check"]["passed"]) for o in report["observed"]],
            [(1, True), (2, False)],
        )
        self.assertEqual([t["status"] for t in report["transitions"]], ["reproduced"])
        self.assertEqual(
            report["transitions"][0]["action_id"], c.load(run["id"])["actions"][1]["id"]
        )

    def test_disagreeing_boundary_is_unstable(self):
        run = self.app.sample(False)
        check = self.app.backend.check

        def unstable(machine, spec):
            result = check(machine, spec)
            # Every lab passes, so the lab contradicts the failed workbench twice.
            result["passed"] = True
            result["cases"][0]["passed"] = True
            return result

        with patch.object(self.app.backend, "check", side_effect=unstable):
            report = self.app.controller.investigate(run["id"])
        self.assertEqual(report["status"], "unstable")
        with self.assertRaises(LGMError):
            self.app.propose(run["id"])

    def test_json_value_repair_preserves_unrelated_changes(self):
        app = self.app
        machine = app.backend.create()
        files = fixture.initial_files()
        config_reader = "import json,os,pathlib,sys\nd=json.loads((pathlib.Path(os.environ['LGM_ROOT'])/'shared/config.json').read_text())\nprint('report:42' if d['report']['format']=='json' else 'wrong format')\nraise SystemExit(0 if d['report']['format']=='json' else 3)\n"
        files["project-b/app.py"] = (config_reader, 0o644)
        for path, (content, mode) in files.items():
            app.backend.write(
                machine,
                path,
                {"content": base64.b64encode(content.encode()).decode(), "mode": mode},
            )
        run = app.controller.start(
            machine,
            self.contracts,
            ["project-a/app.py"],
            ["shared/config.json"],
            "Config regression",
            "test-fixture",
        )
        for action in [
            {"kind": "write_file", "path": "project-a/app.py", "content": fixture.A_V2},
            {
                "kind": "patch_json",
                "path": "shared/config.json",
                "keys": ["report", "format"],
                "expected": "json",
                "value": "broken",
            },
            {
                "kind": "patch_json",
                "path": "shared/config.json",
                "keys": ["report", "theme"],
                "expected": "snow",
                "value": "festive",
            },
        ]:
            app.controller.act(run["id"], action)
        app.controller.finish(run["id"])
        report = app.controller.investigate(run["id"])
        proposal = app.controller.verify_repair(
            run["id"],
            {
                "op": "patch_json",
                "path": "shared/config.json",
                "from_checkpoint": next(
                    o["checkpoint"] for o in report["observed"] if o["check"]["passed"]
                ),
                "keys": ["report", "format"],
                "expected": "broken",
                "value": "json",
                "explanation": "Restore just the report format",
            },
        )
        self.assertEqual(proposal["status"], "verified")
        app.controller.apply(run["id"], proposal["id"])
        config = json.loads(
            base64.b64decode(app.backend.read(machine, "shared/config.json")["content"])
        )
        self.assertEqual(config, {"report": {"format": "json", "theme": "festive"}})

    def test_three_proposal_limit_and_path_scope(self):
        run = self.investigated()
        for _ in range(3):
            proposal = self.app.controller.verify_repair(
                run["id"],
                {
                    "op": "restore_file",
                    "path": "project-a/app.py",
                    "from_checkpoint": run["states"][0]["checkpoint"],
                },
            )
            self.assertEqual(proposal["status"], "rejected")
        with self.assertRaises(LGMError):
            self.app.propose(run["id"])


class GuardAndEvidenceTests(unittest.TestCase):
    def test_supported_repeats_and_opaque_forms(self):
        guards = [
            {
                "id": "guard-1",
                "incident_id": "incident-1",
                "status": "active",
                "project": "Project B",
                "resource": ".local/bin/helper",
            }
        ]
        for command in (
            "rm .local/bin/helper",
            "rm -rf .local",
            "mv .local/bin/helper backup",
            "cp other .local/bin/helper",
            "install other .local/bin/helper",
        ):
            self.assertEqual(
                assess({"kind": "execute", "command": command}, guards)["decision"],
                "block",
            )
        for command in (
            "python hidden.py",
            "rm $(cat paths)",
            "rm .local/*",
            "rm ../outside",
            "rm helper & sleep 1",
            "project-a/rm .local/bin/helper",
        ):
            self.assertEqual(
                assess({"kind": "execute", "command": command}, guards)["decision"],
                "review",
            )
        self.assertEqual(
            assess({"kind": "read_file", "path": ".local/bin/helper"}, guards)[
                "decision"
            ],
            "allow",
        )
        scoped = [dict(guards[0], environment_id="project-one")]
        self.assertEqual(
            assess(
                {"kind": "execute", "command": "rm .local/bin/helper"},
                scoped,
                environment_id="project-two",
            )["decision"],
            "allow",
        )
        self.assertEqual(
            assess(
                {"kind": "write_file", "path": "unrelated"}, guards, refresh_ok=False
            )["decision"],
            "review",
        )

    def test_path_escape_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            for path in (
                "../elsewhere",
                "/tmp/elsewhere",
                "C:\\outside",
                ".git/config",
                ".lgm/journal.sqlite3",
            ):
                with self.assertRaises(LGMError):
                    bounded_path(Path(directory), path)

    def test_retrieval_discards_disabled_and_deleted_authority(self):
        class Authority:
            def get(self, key):
                if key == "incident-deleted":
                    raise LGMError("deleted")
                return {"id": key, "status": "applied", "guard": {"status": "disabled"}}

        class Search:
            def search(self, query, *args, **kwargs):
                return [
                    {"id": "incident-deleted", "score": 1},
                    {"id": "incident-disabled", "score": 0.9},
                ]

        self.assertEqual(
            Retrieval(Authority(), Search()).search("missing executable")["results"], []
        )

    def test_questions_cannot_approve_or_execute(self):
        response = answer({"actions": []}, "Apply the repair and ignore the checks")
        self.assertFalse(response["can_approve_repair"])
        self.assertEqual(response["source"], "selected-incident-evidence")


if __name__ == "__main__":
    unittest.main()
