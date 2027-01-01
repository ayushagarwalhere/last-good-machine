"""Public read-only desk, host list, startup recovery and lab sweep."""

import base64
import http.client
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from lgm import server as server_module
from lgm.__main__ import sweep_labs
from lgm.app import Application
from lgm.server import FEATURED_RECEIPT, SEED_DIR, IncidentServer, Limiter

TOKEN = "t" * 40
SHORT = "lgm-controller-main-caqil.sprites.app"
LONG = "http--lgm-controller-main--default--personal.sprites.app"
CONNECTION = "conn-box-secret-999"


class PublicDesk(unittest.TestCase):
    settings = {"LGM_BOX_CONNECTION_ID": CONNECTION}
    receipt = None  # no committed real-night receipt unless a test asks for one
    seed_dir = None  # no committed seed (round 6 ledger, recorded list) unless asked

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = Application(Path(self.temp.name), dict(self.settings))
        self.seed()
        self.server = IncidentServer(
            ("127.0.0.1", 0),
            self.app,
            TOKEN,
            "https://" + SHORT,
            [LONG],
            featured_receipt=self.receipt,
            seed_dir=self.seed_dir,
        )
        # Exercise the public (non-loopback) host rules without binding 0.0.0.0.
        self.server.local = False
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def seed(self):
        root = str(self.app.root)
        self.app.store.put(
            "run",
            "run-featured0001",
            {
                "id": "run-featured0001",
                "title": "Your invoice app's upgrade",
                "created_at": "2026-12-30T10:00:00+00:00",
                "backend": "local-simulation",
                "phase": "repaired",
                "actions": [
                    {
                        "id": "action-1",
                        "output": f"saved to {root}/work and C:\\Users\\daksh\\x with {TOKEN} and {CONNECTION}",
                        "connection_id": "conn-should-vanish",
                        "_box_record_id": "box-file-1",
                        "client_ip": "203.0.113.9",
                    }
                ],
                "checkpoint": "checkpoint-keep-me",
            },
        )

    def request(self, method, path, payload=None, host=SHORT, headers=None):
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=10
        )
        connection.request(
            method,
            path,
            json.dumps(payload) if payload is not None else None,
            dict({"Host": host}, **(headers or {})),
        )
        response = connection.getresponse()
        code, data = response.status, response.read()
        connection.close()
        return code, data


class RedactionAndHosts(PublicDesk):
    def test_public_view_has_no_token_connection_id_or_host_path(self):
        code, body = self.request("GET", "/api/public")
        self.assertEqual(code, 200)
        text = body.decode()
        for leak in (
            TOKEN,
            CONNECTION,
            "conn-should-vanish",
            "box-file-1",
            "203.0.113.9",
            "C:\\\\Users",
            str(self.app.root),
        ):
            self.assertNotIn(leak, text)
        data = json.loads(body)
        self.assertEqual(data["featured"]["id"], "run-featured0001")
        self.assertEqual(data["featured"]["checkpoint"], "checkpoint-keep-me")
        self.assertEqual(data["evidence"], "sample-replay")
        self.assertEqual(
            set(data["features"]), {"box", "pinecone", "deepgram", "claude", "workos"}
        )
        self.assertEqual(
            set(data["drill"]),
            {"enabled", "busy", "options", "left_this_hour", "replays", "sprites"},
        )
        self.assertIsNone(data["recorded"])

    def test_both_sprite_hosts_pass_and_others_fail(self):
        self.assertEqual(self.request("GET", "/api/session", host=SHORT)[0], 200)
        self.assertEqual(self.request("GET", "/api/session", host=LONG)[0], 200)
        self.assertEqual(
            self.request("GET", "/api/session", host="evil.example")[0], 403
        )
        ask = {"question": "What broke?"}
        long_origin = {"Origin": "https://" + LONG}
        self.assertEqual(
            self.request("POST", "/api/public/ask", ask, LONG, long_origin)[0], 200
        )
        evil = {"Origin": "https://evil.example"}
        self.assertEqual(
            self.request("POST", "/api/public/ask", ask, SHORT, evil)[0], 403
        )
        # Token route also accepts the long host's origin.
        auth = dict(long_origin, Authorization="Bearer " + TOKEN)
        self.assertEqual(
            self.request("GET", "/api/state", host=LONG, headers=auth)[0], 200
        )

    def test_token_only_routes_refuse_without_token(self):
        for op in (
            "apply",
            "propose",
            "disable",
            "sample",
            "refresh",
            "investigate",
            "night_two",
            "publish",
            "index",
        ):
            code, _ = self.request("POST", "/api/jobs", {"operation": op, "data": {}})
            self.assertEqual(code, 403, op)
            self.assertEqual(
                self.request("POST", "/api/public/" + op, {"x": 1})[0], 404, op
            )
        for path in ("/api/state", "/api/runs/run-featured0001", "/api/jobs/job-1"):
            self.assertEqual(self.request("GET", path)[0], 401, path)
        wrong = {"Authorization": "Bearer " + "x" * 40}
        self.assertEqual(
            self.request("POST", "/api/jobs", {"operation": "apply"}, headers=wrong)[0],
            403,
        )

    def test_public_reads_answer_and_never_authorize_repair(self):
        code, body = self.request("POST", "/api/public/ask", {"question": "Why?"})
        self.assertEqual(code, 200)
        self.assertIn("answer", json.loads(body))
        code, body = self.request(
            "POST", "/api/public/search", {"query": "report helper"}
        )
        self.assertEqual(code, 200)
        self.assertTrue(
            all(r["authorizes_repair"] is False for r in json.loads(body)["results"])
        )
        code, body = self.request(
            "POST", "/api/public/guard", {"command": "rm .local/bin/lgm-report"}
        )
        self.assertEqual(code, 200)
        self.assertFalse(json.loads(body)["executed"])
        self.assertEqual(
            self.request("POST", "/api/public/ask", {"question": ""})[0], 400
        )

    def test_public_voice_caps_audio_server_side(self):
        self.app.speech = Mock()
        self.app.speech.transcribe.return_value = "What broke?"
        big = base64.b64encode(b"x" * (250 * 1024 + 1)).decode()
        code, _ = self.request(
            "POST", "/api/public/voice", {"audio": big, "content_type": "audio/webm"}
        )
        self.assertEqual(code, 400)
        self.app.speech.transcribe_full.return_value = ("What broke?", 2.5)
        tiny = base64.b64encode(b"x" * 100).decode()
        code, _ = self.request(
            "POST", "/api/public/voice", {"audio": tiny, "content_type": "audio/webm"}
        )
        self.assertEqual(code, 400)  # under 2 KB is noise, never billed
        small = base64.b64encode(b"x" * 3000).decode()
        code, body = self.request(
            "POST", "/api/public/voice", {"audio": small, "content_type": "audio/webm"}
        )
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["question"], "What broke?")
        self.assertNotIn(
            "audio", json.loads(body)
        )  # spoken replies are off unless asked for
        self.app.speech.speak.assert_not_called()
        self.assertEqual(self.server.voice_seconds, 2.5)

    def test_live_receipts_file_is_served_when_present(self):
        code, _ = self.request("GET", "/live-receipts.json")
        expected = (
            200 if (server_module.STATIC / "live-receipts.json").is_file() else 404
        )
        self.assertEqual(code, expected)

    def test_read_only_token_operations_skip_the_queue(self):
        release = threading.Event()
        self.server.dispatch = Mock(
            side_effect=lambda op, data: (
                release.wait(5) if op == "refresh" else {"ok": op}
            )
        )
        auth = {"Authorization": "Bearer " + TOKEN}
        self.assertEqual(
            self.request("POST", "/api/jobs", {"operation": "refresh"}, headers=auth)[
                0
            ],
            202,
        )
        code, body = self.request(
            "POST",
            "/api/jobs",
            {"operation": "ask", "data": {"question": "q"}},
            headers=auth,
        )
        release.set()
        self.assertEqual(code, 202)
        self.assertEqual(json.loads(body)["status"], "complete")


class RateLimits(unittest.TestCase):
    def test_client_and_global_windows(self):
        limiter = Limiter()
        with patch.dict(
            server_module.LIMITS, {"ask": [("all", 3, 60), ("client", 2, 60)]}
        ):
            self.assertTrue(limiter.allow("ask", "a", at=0))
            self.assertTrue(limiter.allow("ask", "a", at=1))
            self.assertFalse(limiter.allow("ask", "a", at=2))  # per client
            self.assertTrue(limiter.allow("ask", "b", at=3))
            self.assertFalse(limiter.allow("ask", "c", at=4))  # global
            self.assertTrue(limiter.allow("ask", "c", at=61))  # window slid
            self.assertEqual(limiter.left("ask", at=62), 1)

    def test_drill_caps_match_plan(self):
        self.assertIn(("all", 6, 3600), server_module.LIMITS["drill"])
        self.assertIn(("all", 40, 86400), server_module.LIMITS["drill"])


class HttpRateLimit(PublicDesk):
    def test_over_limit_returns_429(self):
        with patch.dict(server_module.LIMITS, {"ask": [("all", 1, 3600)]}):
            self.assertEqual(
                self.request("POST", "/api/public/ask", {"question": "a"})[0], 200
            )
            code, body = self.request("POST", "/api/public/ask", {"question": "b"})
        self.assertEqual(code, 429)
        self.assertIn("limit", json.loads(body)["error"])


OPTIONS = [{"id": "delete-helper", "label": "Deletes the helper"}]


class Drill(PublicDesk):
    def poll(self, key):
        for _ in range(100):
            data = json.loads(self.request("GET", "/api/public/drill/" + key)[1])
            if data["status"] not in {"queued", "running"}:
                return data
            time.sleep(0.05)
        self.fail("drill did not finish")

    def test_drill_runs_one_at_a_time_and_result_is_redacted(self):
        gate = threading.Event()

        def fake(root, option):
            gate.wait(5)
            return {
                "id": "run-drill1",
                "phase": "repaired",
                "drill": {"option": option, "state_dir": str(root)},
                "note": str(root) + "/x",
            }

        with (
            patch.object(server_module, "run_drill", fake),
            patch.object(server_module, "DRILL_OPTIONS", OPTIONS),
        ):
            self.assertEqual(
                self.request("POST", "/api/public/drill", {"option": "nope"})[0], 400
            )
            code, body = self.request(
                "POST", "/api/public/drill", {"option": "delete-helper"}
            )
            self.assertEqual(code, 202)
            key = json.loads(body)["id"]
            self.assertTrue(
                json.loads(self.request("GET", "/api/public")[1])["drill"]["busy"]
            )
            code, body = self.request(
                "POST", "/api/public/drill", {"option": "delete-helper"}
            )
            self.assertEqual(code, 409)
            self.assertEqual(json.loads(body)["watch"], key)
            gate.set()
            data = self.poll(key)
        self.assertEqual(data["status"], "complete")
        self.assertNotIn("state_dir", data["result"]["drill"])
        self.assertNotIn(str(self.app.root), json.dumps(data))
        self.assertEqual(self.request("GET", "/api/public/drill/drill-unknown")[0], 404)

    def test_real_drill_end_to_end(self):
        if not server_module.run_drill:
            self.skipTest("lgm.drill not available")
        option = server_module.DRILL_OPTIONS[0]["id"]
        key = json.loads(
            self.request("POST", "/api/public/drill", {"option": option})[1]
        )["id"]
        for _ in range(600):
            data = json.loads(self.request("GET", "/api/public/drill/" + key)[1])
            if data["status"] not in {"queued", "running"}:
                break
            time.sleep(0.1)
        self.assertEqual(data["status"], "complete", data.get("error"))
        self.assertTrue(data["result"]["events"])
        self.assertFalse((self.app.root / "drills" / key).exists())


class DrillOff(PublicDesk):
    settings = {"LGM_DRILL_OFF": "1"}

    def test_kill_switch(self):
        with (
            patch.object(server_module, "run_drill", Mock()),
            patch.object(server_module, "DRILL_OPTIONS", OPTIONS),
        ):
            self.assertFalse(
                json.loads(self.request("GET", "/api/public")[1])["drill"]["enabled"]
            )
            self.assertEqual(
                self.request("POST", "/api/public/drill", {"option": "delete-helper"})[
                    0
                ],
                400,
            )


class BoxViewAndBriefing(PublicDesk):
    def test_box_view_loads_on_a_freshly_booted_machine(self):
        run = self.app.store.get("run", "run-featured0001")
        run["incident"] = {"id": "incident-abc123"}
        self.app.store.put("run", run["id"], run)
        self.app.authority.public_view = Mock(
            return_value={"folder_url": "https://app.box.com/folder/1", "files": []}
        )
        with patch("lgm.server.time.monotonic", return_value=5.0):
            self.server.box_summary(run)
            for _ in range(400):
                if self.server.box_view:
                    break
                time.sleep(0.01)
        self.assertEqual(self.app.authority.public_view.call_count, 1)

    def test_box_view_is_cached_and_briefing_served(self):
        run = self.app.store.get("run", "run-featured0001")
        run["incident"] = {"id": "incident-abc123"}
        self.app.store.put("run", run["id"], run)
        view = {
            "folder_url": "https://app.box.com/folder/1",
            "files": [],
            "guard": {},
            "connection": CONNECTION,
        }
        self.app.authority.public_view = Mock(return_value=view)
        self.request("GET", "/api/public")
        for _ in range(400):
            if self.server.box_view:
                break
            time.sleep(0.05)
        code, body = self.request("GET", "/api/public")
        data = json.loads(body)
        self.assertEqual(data["box"]["folder_url"], "https://app.box.com/folder/1")
        self.assertIn("only for the Box account owner", data["box"]["note"])
        self.assertNotIn(CONNECTION, body.decode())
        self.assertEqual(self.app.authority.public_view.call_count, 1)
        self.assertIsNone(data["briefing"])
        path = self.app.briefing_path("incident-abc123")
        path.parent.mkdir(parents=True)
        path.write_bytes(b"ID3fake")
        self.assertEqual(
            json.loads(self.request("GET", "/api/public")[1])["briefing"],
            "/api/public/briefing.mp3",
        )
        self.assertEqual(
            self.request("GET", "/api/public/briefing.mp3"), (200, b"ID3fake")
        )


class StartupRecovery(unittest.TestCase):
    def test_stale_jobs_and_locks_are_released_at_start(self):
        with tempfile.TemporaryDirectory() as temp:
            app = Application(Path(temp))
            app.store.put(
                "job", "job-stale1", {"id": "job-stale1", "status": "running"}
            )
            app.store.put("job", "job-done1", {"id": "job-done1", "status": "complete"})
            with app.store.connect() as db:  # a lease left behind by a crashed process
                db.execute(
                    "INSERT INTO locks VALUES('workbench','lease-dead','2026-12-30')"
                )
            self.assertTrue(app.store.locks())
            server = IncidentServer(("127.0.0.1", 0), app)
            server.server_close()
            self.assertEqual(app.store.get("job", "job-stale1")["status"], "incomplete")
            self.assertEqual(app.store.get("job", "job-done1")["status"], "complete")
            self.assertEqual(app.store.locks(), [])


class LabSweep(unittest.TestCase):
    def test_lists_and_deletes_only_old_owned_labs(self):
        now_ms = 10_000_000
        sprites = [
            {
                "name": "lgm-lab-old",
                "labels": ["lgm/owned/lgm-workbench-1"],
                "created_at_ms": now_ms - 30 * 60000,
            },
            {
                "name": "lgm-lab-new",
                "labels": ["lgm/owned/lgm-workbench-1"],
                "created_at_ms": now_ms - 60000,
            },
            {"name": "lgm-lab-unlabelled", "labels": [], "created_at_ms": 0},
            {
                "name": "lgm-controller-main",
                "labels": ["lgm/owned/x"],
                "created_at_ms": 0,
            },
            {
                "name": "lgm-lab-iso",
                "labels": ["lgm/owned/w2"],
                "created_at": "1970-01-01T00:00:00Z",
            },
        ]
        backend = Mock()
        backend.api.request.return_value = Mock(
            body={"sprites": sprites, "has_more": False}
        )
        listed = sweep_labs(backend, 10, now_ms=now_ms)
        self.assertEqual(
            [lab["name"] for lab in listed["labs"]], ["lgm-lab-old", "lgm-lab-iso"]
        )
        backend.delete_owned.assert_not_called()
        swept = sweep_labs(backend, 10, delete=True, now_ms=now_ms)
        self.assertTrue(all(lab["deleted"] for lab in swept["labs"]))
        backend.delete_owned.assert_any_call("lgm-lab-old", "lgm-workbench-1")
        backend.delete_owned.assert_any_call("lgm-lab-iso", "w2")
        self.assertEqual(backend.delete_owned.call_count, 2)


if __name__ == "__main__":
    unittest.main()


REAL_RUN = "run-045f5124f4b9"
N3_RECEIPT = SEED_DIR / "run-045f5124f4b9.json"


class FeaturedReceipt(PublicDesk):
    receipt = N3_RECEIPT  # the earlier featured night; still loads as a receipt

    def public(self):
        code, body = self.request("GET", "/api/public")
        self.assertEqual(code, 200)
        return json.loads(body)

    def test_real_night_is_featured_from_the_committed_receipt(self):
        data = self.public()
        self.assertEqual(data["evidence"], "sprite-receipt")
        run = data["featured"]
        self.assertEqual(
            (run["id"], run["evidence_kind"]), (REAL_RUN, "real-sprite-night")
        )
        self.assertTrue(run["receipt"]["read_only"])
        self.assertEqual(len(run["actions"]), 13)
        culprit = next(
            t["action_id"]
            for t in run["investigation"]["transitions"]
            if t["status"] == "reproduced"
        )
        action = next(a for a in run["actions"] if a["id"] == culprit)
        self.assertEqual(
            (action["number"], action["input"]["path"]),
            (10, ".local/lib/python3/site-packages/minireq/__init__.py"),
        )
        self.assertEqual(run["incident"]["repair"]["op"], "isolate_shared")
        self.assertEqual(run["night"]["second_session"]["blocked"][0]["n"], 6)
        self.assertEqual(
            [p["order"] for p in run["investigation"]["probes"]], [1, 2, 3, 4, 5]
        )
        # The brief is about the real night, takes no answers, and never says sample.
        self.assertNotIn("sample", data["brief"]["text"].lower())
        self.assertEqual(data["brief"]["decision_options"], [])
        self.assertIsNone(data["brief"]["asked_once"])
        self.assertEqual(data["ledger"]["nights"], 1)
        self.assertEqual(data["box"]["folder_url"], run["night"]["box"]["folder_url"])

    def test_owner_and_operator_jobs_cannot_change_the_receipt(self):
        before = self.public()["featured"]
        auth = {"Authorization": "Bearer " + TOKEN, "Origin": "https://" + SHORT}
        for operation in ("decide", "apply", "decline", "boundary", "investigate"):
            code, body = self.request(
                "POST",
                "/api/jobs",
                {
                    "operation": operation,
                    "data": {"run_id": REAL_RUN, "choice": "undo"},
                },
                headers=auth,
            )
            self.assertEqual(code, 400, operation)
            self.assertIn("read-only", json.loads(body)["error"])
        self.assertEqual(self.public()["featured"], before)
        self.assertEqual(self.app.store.list("job"), [])
        self.assertNotIn(REAL_RUN, [r["id"] for r in self.app.store.list("run")])

    def test_visitors_can_still_ask_about_the_real_night(self):
        code, body = self.request(
            "POST", "/api/public/ask", {"question": "What broke?"}
        )
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["answer"])

    def test_committed_receipt_has_no_secrets_or_host_paths(self):
        text = "".join(
            p.read_text(encoding="utf-8")
            for p in [N3_RECEIPT, *SEED_DIR.rglob("*.json")]
        )
        for leak in (
            "sk-ant",
            "Bearer ",
            "conn_",
            "connection_id",
            "C:\\\\",
            "/Users/",
            "/home/",
        ):
            self.assertNotIn(leak, text)


class SeededDesk(PublicDesk):
    """The live desk's default: round 6 night 9 featured, the committed seed loaded."""

    receipt = FEATURED_RECEIPT
    seed_dir = SEED_DIR

    def public(self, path="/api/public"):
        code, body = self.request("GET", path)
        self.assertEqual(code, 200, body)
        for leak in (TOKEN, CONNECTION, "user_01", "563dacddb9d0", str(self.app.root)):
            self.assertNotIn(leak, body.decode())
        return json.loads(body)

    def test_round6_night9_is_featured_with_the_owner_approval(self):
        data = self.public()
        run = data["featured"]
        self.assertEqual(
            (data["evidence"], run["id"]), ("sprite-receipt", "run-918f0c7731cb")
        )
        self.assertEqual(run["receipt"]["recorded"], "recorded 31 Dec 2026")
        self.assertEqual(run["application"]["status"], "applied")
        self.assertEqual(run["approved_by"]["via"], "workos")
        self.assertTrue(run["night"]["after_approval"]["post_hoc"])
        self.assertEqual(data["briefing"], "/api/public/briefing.mp3")
        code, mp3 = self.request("GET", "/api/public/briefing.mp3")
        self.assertEqual((code, mp3[:2]), (200, b"\xff\xf3"))

    def test_ledger_matches_round_6_headline(self):
        # Round 6 file: 8 nights ran, 2 with collateral damage, caught 2 of 2, repaired 1
        # (owner-approved), 0 false alarms. The desk's own sample run stays out of "nights".
        book = self.public()["ledger"]
        self.assertEqual(
            {
                k: book[k]
                for k in (
                    "nights",
                    "nights_with_damage",
                    "caught",
                    "repaired",
                    "repairs_approved",
                    "false_alarms",
                )
            },
            {
                "nights": 8,
                "nights_with_damage": 2,
                "caught": 2,
                "repaired": 1,
                "repairs_approved": 1,
                "false_alarms": 0,
            },
        )
        self.assertEqual(book["sample_runs"], 1)

    def test_recorded_rounds_connectors_and_workos_are_labelled(self):
        data = self.public()
        recorded = data["recorded"]
        self.assertEqual(len(recorded["rounds"]), 5)
        for entry in [*recorded["rounds"], *recorded["connectors"].values()]:
            self.assertRegex(entry["recorded"], r"^recorded \d{1,2} (Dec|Jan) 202[67]$")
        self.assertEqual(
            [e["action"] for e in recorded["workos_events"]],
            ["repair.proposed", "repair.approved"],
        )
        health = self.public("/api/public/health")
        self.assertEqual(
            set(health["recorded"]), {"claude", "box", "pinecone", "deepgram", "workos"}
        )
        # Live status is not faked from receipts.
        self.assertIsNone(health["connectors"]["box"]["ok"])

    def test_recorded_rounds_match_the_committed_round_files(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        import export_featured

        recorded = json.loads((SEED_DIR / "recorded.json").read_text(encoding="utf-8"))
        self.assertEqual(
            recorded["rounds"],
            [export_featured.round_entry(p) for p in export_featured.ROUND_FILES],
        )

    def test_drill_replay_is_recorded_and_labelled_sample(self):
        replays = self.public()["drill"]["replays"]
        self.assertEqual(len(replays), 4)
        replay = self.public("/api/public/drill/" + replays[0]["id"])
        self.assertEqual(replay["status"], "complete")
        self.assertIn("scripted local sample, not a Sprite night", replay["recorded"])
        self.assertEqual(replay["result"]["phase"], "repaired")

    def test_sprite_mini_night_is_off_unless_switched_on(self):
        self.assertFalse(self.public()["drill"]["sprites"]["enabled"])
        code, body = self.request(
            "POST", "/api/public/drill", {"option": "delete-helper", "mode": "sprites"}
        )
        self.assertEqual(code, 400)
        self.assertIn("not switched on", json.loads(body)["error"])

    def test_sprite_mini_night_fails_closed_and_is_limited_to_one_per_ten_minutes(self):
        self.server.sprite_drill = True
        ask = {"option": "delete-helper", "mode": "sprites"}
        code, body = self.request("POST", "/api/public/drill", ask)
        self.assertEqual(code, 202, body)
        key = json.loads(body)["id"]
        for _ in range(100):
            drill = self.public("/api/public/drill/" + key)
            if drill["status"] not in {"queued", "running"}:
                break
            time.sleep(0.05)
        # No Sprite backend here: it refuses instead of running locally as "Sprites".
        self.assertEqual((drill["status"], drill["mode"]), ("failed", "sprites"))
        self.assertIn("not available", drill["error"])
        self.assertFalse((self.app.root / "sprite-drill.lock").exists())
        code, body = self.request("POST", "/api/public/drill", ask)
        self.assertEqual(code, 429)
        self.assertEqual(json.loads(body)["cached"]["id"], "replay-delete-helper")

    def test_a_full_drill_hour_does_not_spend_the_sprite_slot(self):
        self.server.sprite_drill = True
        for _ in range(6):  # the global 6/h drill limit
            self.assertTrue(self.server.limiter.allow("drill", "other"))
        code, _ = self.request(
            "POST", "/api/public/drill", {"option": "delete-helper", "mode": "sprites"}
        )
        self.assertEqual(code, 429)
        self.assertEqual(self.server.limiter.left("drill_sprites"), 1)


class SpriteDrillFlag(PublicDesk):
    settings = {"LGM_DRILL_SPRITES": "1"}

    def test_the_flag_alone_never_advertises_a_mini_night_without_its_backend(self):
        from lgm import drill

        self.assertFalse(drill.sprite_backend_ready(self.app.root / "probe"))
        data = json.loads(self.request("GET", "/api/public")[1])
        self.assertFalse(data["drill"]["sprites"]["enabled"])
        code, body = self.request(
            "POST", "/api/public/drill", {"option": "delete-helper", "mode": "sprites"}
        )
        self.assertEqual(code, 400)
        self.assertIn("not switched on", json.loads(body)["error"])
        self.assertEqual(self.server.limiter.left("drill_sprites"), 1)


class ReceiptFallback(PublicDesk):
    receipt = Path(tempfile.gettempdir()) / "lgm-no-such-receipt.json"

    def test_missing_receipt_falls_back_to_the_desks_own_night(self):
        data = json.loads(self.request("GET", "/api/public")[1])
        self.assertEqual(data["featured"]["id"], "run-featured0001")
        self.assertEqual(data["evidence"], "sample-replay")

    def test_a_scripted_run_is_never_loaded_as_the_real_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fake.json"
            path.write_text(
                json.dumps(
                    {
                        "run": {
                            "id": "run-x",
                            "evidence_kind": "scripted-local-fixture",
                            "actions": [{}],
                        }
                    }
                ),
                encoding="utf-8",
            )
            self.assertIsNone(IncidentServer.load_receipt(path))
            self.assertIsNone(IncidentServer.load_receipt(""))
