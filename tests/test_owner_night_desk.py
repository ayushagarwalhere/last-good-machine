"""Held owner-governed nights (the nights' store, a kept bench) decided on the desk through the
same WorkOS step-up as the desk's own repairs, with the fake WorkOS gateway. The operator CLI
stays as a fallback and is journaled as the operator, never as WorkOS."""

import contextlib
import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch

import tests.test_workos as tw
from lgm import automation
from lgm.__main__ import main
from lgm.app import Application
from lgm.integrations import audit_events
from lgm.server import IncidentServer


class OwnerNightOnTheDesk(unittest.TestCase):
    call = tw.OwnerSignIn.call

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.receipts = self.dir / "nights"
        self.status = self.dir / "owner-nights.json"
        self.app = Application(
            self.dir / "desk",
            {
                "LGM_REPAIR_APPROVAL": "stepup",
                "LGM_WORKOS_APPROVER_ROLE": "admin",
                "LGM_NIGHT_RECEIPTS": str(self.receipts),
                "LGM_OWNER_NIGHTS_STATUS": str(self.status),
            },
        )
        self.gateway = tw.FakeGateway()
        self.app.workos = tw.workos(self.gateway, self.dir)
        self.nights = Application(self.dir / "nights-state")
        self.run = self.held_night()
        self.server = IncidentServer(
            ("127.0.0.1", 0), self.app, tw.TOKEN, nights=self.nights
        )
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()

        def stop():
            self.server.shutdown()
            self.server.server_close()
            thread.join()

        self.addCleanup(stop)
        self.host = f"127.0.0.1:{self.server.server_port}"

    def held_night(self, kind=automation.OWNER_EVIDENCE):
        """A night holding its verified repair on the kept bench, as owner_night leaves it."""
        run = self.nights.sample()
        self.nights.controller.investigate(run["id"])
        self.nights.propose(run["id"])
        self.nights.backend.bench = run["machine"]
        stored = self.nights.store.get("run", run["id"])
        stored["evidence_kind"] = kind
        self.nights.controller.save(stored)
        held = {"id": run["id"], "phase": "awaiting_approval"}
        self.status.write_text(
            json.dumps(
                {"bench": "held", "held_run": held, "blocked": "bench held by ..."}
            )
        )
        return stored

    def phase(self):
        return self.nights.store.get("run", self.run["id"])["phase"]

    def audit(self):
        r, body = self.call("GET", "/api/public/audit")
        self.assertEqual(r.status, 200, body)
        return json.loads(body)

    def sign_in(self, url, before_callback=None):
        r, body = self.call("GET", url)
        self.assertEqual(r.status, 302, body)
        query = dict(
            urllib.parse.parse_qsl(urllib.parse.urlsplit(r.getheader("Location")).query)
        )
        self.assertEqual(query["max_age"], "0")  # a fresh sign-in, every time
        if before_callback:
            before_callback()
        return self.call(
            "GET",
            "/auth/callback?"
            + urllib.parse.urlencode({"code": "c", "state": query["state"]}),
        )

    def wait_job(self):
        """The decision job, once it has finished (receipt and tonight line included)."""
        for _ in range(100):
            [job] = self.app.store.list("job")
            if job["status"] in {"complete", "failed"}:
                return job
            threading.Event().wait(0.1)
        self.fail("the decision job did not finish")

    def test_pending_owner_night_is_listed(self):
        [waiting] = self.audit()["pending"]
        self.assertEqual(
            {k: waiting[k] for k in ("run_id", "owner_night")},
            {"run_id": self.run["id"], "owner_night": True},
        )
        self.assertEqual(
            waiting["approve_url"], "/auth/login?approve=" + self.run["id"]
        )
        self.assertEqual(
            waiting["decline_url"], "/auth/login?decline=" + self.run["id"]
        )

    def test_non_admin_is_refused_and_journaled_in_the_nights_store(self):
        self.gateway.role = "member"
        for url in ("approve", "decline"):
            r, body = self.sign_in(f"/auth/login?{url}=" + self.run["id"])
            self.assertEqual(r.status, 403, body)
            self.assertIn(b"Nothing was changed", body)
        self.assertEqual(self.phase(), "awaiting_approval")
        refused = [
            e["body"]
            for e in self.nights.store.events(self.run["id"])
            if e["kind"] == "approval_refused"
        ]
        self.assertEqual([b["role"] for b in refused], ["member", "member"])
        self.assertEqual(
            [b["operation"].split(":")[0] for b in refused], ["apply", "decline"]
        )
        rows = [r for r in self.audit()["trail"] if r["run_id"] == self.run["id"]]
        self.assertEqual([r["decision"] for r in rows], ["refused", "refused"])

    def test_admin_fresh_sign_in_approves_and_releases_the_bench(self):
        r, body = self.sign_in("/auth/login?approve=" + self.run["id"])
        self.assertEqual(r.status, 200, body)
        self.assertIn(b"Approved", body)
        self.assertEqual(self.wait_job()["status"], "complete")
        self.assertEqual(self.phase(), "repaired")
        stored = self.nights.store.get("run", self.run["id"])
        who = stored["approved_by"]
        self.assertEqual((who["via"], who["step_up"]), ("workos", True))
        self.assertIsNone(automation.bench_hold(self.nights))
        status = json.loads(self.status.read_text())
        self.assertEqual((status["bench"], status["held_run"]), ("free", None))
        self.assertIsNone(status["blocked"])
        receipt = json.loads((self.receipts / f"{self.run['id']}.json").read_text())
        self.assertEqual(receipt["phase"], "repaired")
        [row] = [
            r
            for r in self.audit()["trail"]
            if r["run_id"] == self.run["id"] and r["source"] == "live journal"
        ]
        self.assertEqual(
            (row["decision"], row["actor_type"], row["role"], row["via"]),
            ("approved", "user", "admin", "workos"),
        )
        self.assertEqual(self.audit()["pending"], [])

    def test_decline_releases_the_bench(self):
        r, body = self.sign_in("/auth/login?decline=" + self.run["id"])
        self.assertEqual(r.status, 200, body)
        self.assertIn(b"Declined", body)
        self.assertEqual(self.wait_job()["status"], "complete")
        self.assertEqual(self.phase(), "declined")
        who = self.nights.store.get("run", self.run["id"])["declined_by"]
        self.assertEqual((who["via"], who["step_up"]), ("workos", True))
        self.assertIsNone(automation.bench_hold(self.nights))
        self.assertEqual(json.loads(self.status.read_text())["bench"], "free")
        rows = [r for r in self.audit()["trail"] if r["run_id"] == self.run["id"]]
        self.assertEqual(rows[0]["decision"], "declined")

    def test_digest_mismatch_is_refused(self):
        def tamper():
            stored = self.nights.store.get("run", self.run["id"])
            stored["proposals"][-1]["expected_state"] = "changed"
            self.nights.store.put("run", self.run["id"], stored)

        r, body = self.sign_in("/auth/login?approve=" + self.run["id"], tamper)
        self.assertEqual(r.status, 400, body)
        self.assertIn(b"changed", body)
        self.assertEqual(self.phase(), "awaiting_approval")
        kinds = [e["kind"] for e in self.nights.store.events(self.run["id"])]
        self.assertIn("approval_refused", kinds)

    def test_a_busy_bench_changes_nothing(self):
        lock = self.nights.store.root / "bench.lock"
        with automation.bench_lock(lock, "owner-governed night"):
            r, body = self.sign_in("/auth/login?approve=" + self.run["id"])
            self.assertEqual(r.status, 200, body)  # queued; the job then fails
            job = self.wait_job()
        self.assertEqual(job["status"], "failed")
        self.assertIn("The bench is in use by", job["error"])
        stored = self.nights.store.get("run", self.run["id"])
        self.assertEqual(stored["phase"], "awaiting_approval")
        self.assertNotIn("approved_by", stored)

    def test_other_nights_in_the_store_are_not_the_desks(self):
        self.nights.controller.decline(self.run["id"], "test reset")
        other = self.held_night(kind="real-sprite-night")  # a pre-registered round's
        self.assertEqual(self.audit()["pending"], [])
        r, _ = self.call("GET", "/auth/login?approve=" + other["id"])
        self.assertEqual(r.status, 409)

    def test_operator_cli_fallback_is_journaled_as_the_operator(self):
        env = self.dir / "night.env"
        env.write_text(
            f"LGM_NIGHT_RECEIPTS={self.receipts}\nLGM_OWNER_NIGHTS_STATUS={self.status}\n"
        )
        argv = ["lgm", "--state", str(self.dir / "nights-state"), "--env-file"]
        argv += [str(env), "decline", self.run["id"], "--reason", "owner said no"]
        with (
            patch.object(sys, "argv", argv),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(main(), 0)
        stored = self.nights.store.get("run", self.run["id"])
        self.assertEqual(stored["phase"], "declined")
        self.assertEqual(stored["declined_by"]["via"], "operator-cli")
        [event] = audit_events("declined", self.run["id"], {"reason": "x"}, stored)
        self.assertEqual(event[1]["type"], "operator")
        [row] = [r for r in self.audit()["trail"] if r["run_id"] == self.run["id"]]
        self.assertEqual(
            (row["actor_type"], row["role"], row["via"]),
            ("operator", "operator", "operator-cli"),
        )
        self.assertEqual(json.loads(self.status.read_text())["bench"], "free")


if __name__ == "__main__":
    unittest.main()
