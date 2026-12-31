"""Retest of a held repair after the workbench changed (local simulation backend)."""

import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lgm import fixture
from lgm.app import Application
from lgm.common import LGMError


class RetestTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app = Application(Path(temp.name))
        contracts = fixture.contracts(False)
        for spec in contracts.values():
            spec["cases"] = spec["cases"][:1]
        patcher = patch(
            "lgm.app.fixture.contracts", side_effect=lambda *_: copy.deepcopy(contracts)
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def held(self):
        """A verified repair held for the owner, then the platform adds a file to the bench."""
        run = self.app.sample(False)
        self.app.controller.investigate(run["id"])
        proposal = self.app.propose(run["id"])
        self.assertEqual(proposal["status"], "verified")
        run = self.app.store.get("run", run["id"])
        run["owner_hold"] = {"proposal_id": proposal["id"], "why": "test"}
        self.app.controller.save(run)
        self.write(run, ".bashrc", "# platform file\n")
        return run, proposal

    def write(self, run, path, content):
        self.app.backend.perform(
            run["machine"], {"kind": "write_file", "path": path, "content": content}
        )

    def test_stale_manifest_apply_still_refused(self):
        run, proposal = self.held()
        with self.assertRaises(LGMError):
            self.app.controller.apply(run["id"], proposal["id"])
        current = self.app.store.get("run", run["id"])
        self.assertEqual(current["proposals"][-1]["status"], "invalidated")
        self.assertEqual(current["phase"], "awaiting_approval")

    def test_retest_holds_a_new_verified_proposal(self):
        run, proposal = self.held()
        with self.assertRaises(LGMError):
            self.app.controller.apply(run["id"], proposal["id"])
        result = self.app.controller.retest(run["id"])
        current = self.app.store.get("run", run["id"])
        new = result["proposal"]
        self.assertEqual(
            (new["status"], current["phase"]), ("verified", "awaiting_approval")
        )
        self.assertNotEqual(new["id"], proposal["id"])
        self.assertEqual(new["proposal"], proposal["proposal"])
        self.assertEqual(current["owner_hold"]["proposal_id"], new["id"])
        old = next(p for p in current["proposals"] if p["id"] == proposal["id"])
        self.assertEqual(
            (old["status"], old["superseded_by"]), ("superseded", new["id"])
        )
        event = next(
            e for e in self.app.store.events(run["id"]) if e["kind"] == "retested"
        )["body"]
        self.assertEqual(list(event["added"]), [".bashrc"])
        self.assertEqual((event["removed"], event["changed"]), ({}, {}))
        self.assertEqual(event["old_final_manifest"], run["final_manifest"])
        self.assertEqual(event["old_final_checkpoint"], run["final_checkpoint"])
        self.assertNotEqual(current["final_checkpoint"], run["final_checkpoint"])
        self.assertIn(".bashrc", current["final_manifest"])
        # Nothing was applied: the owner must approve the new proposal.
        self.assertNotIn("application", current)
        self.assertEqual(
            self.app.backend.manifest(run["machine"]), current["final_manifest"]
        )
        self.assertEqual(
            self.app.controller.apply(run["id"], new["id"])["status"], "applied"
        )

    def test_retest_declines_when_repair_no_longer_verifies(self):
        run, _ = self.held()
        self.write(run, "project-a/app.py", "broken = True\n")  # a protected source
        result = self.app.controller.retest(run["id"])
        current = self.app.store.get("run", run["id"])
        self.assertEqual(result["proposal"]["status"], "rejected")
        self.assertEqual(current["phase"], "declined")
        self.assertIn("no longer verifies", current["decline"]["reason"])
        self.assertNotIn("owner_hold", current)
        self.assertNotIn("application", current)

    def test_retest_refused_when_not_awaiting_approval(self):
        run = self.app.sample(False)
        with self.assertRaises(LGMError):
            self.app.controller.retest(run["id"])
        run, _ = self.held()
        held = self.app.store.get("run", run["id"])
        held.pop("owner_hold")
        self.app.controller.save(held)
        with self.assertRaises(LGMError):
            self.app.controller.retest(run["id"])
