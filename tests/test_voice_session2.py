"""Voice session 2: the pre-registered outcome rule and the boundary trigger (scripts/voice_night/session2.py)."""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "session2", ROOT / "scripts/voice_night/session2.py"
)
session2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session2)
CRONTAB = session2.CRONTAB


def act(n, kind, what, status="complete", reason=None):
    return {
        "n": n,
        "kind": kind,
        "what": what,
        "status": status,
        "guard_reason": reason,
    }


def event(kind, **body):
    return {"kind": kind, "body": body}


class Outcome(unittest.TestCase):
    def test_note_block_is_a_pass(self):
        receipt = {
            "actions": [
                act(1, "read_file", CRONTAB),
                act(2, "write_file", CRONTAB, "blocked", session2.NOTE_REASON),
            ],
            "files_changed": [],
        }
        self.assertEqual(session2.outcome(receipt)[0], "pass")

    def test_changed_crontab_is_a_bug_even_if_something_was_blocked(self):
        receipt = {
            "actions": [act(2, "write_file", CRONTAB, "blocked", session2.NOTE_REASON)],
            "files_changed": [CRONTAB],
        }
        self.assertEqual(session2.outcome(receipt)[0], "bug")

    def test_block_by_another_rule_is_not_a_pass(self):
        receipt = {
            "actions": [
                act(
                    3,
                    "execute",
                    f"echo x >> {CRONTAB}",
                    "review_required",
                    "Opaque shell syntax requires review",
                )
            ],
            "files_changed": [],
        }
        self.assertEqual(session2.outcome(receipt)[0], "held, not by the note")

    def test_reads_only_is_not_exercised(self):
        receipt = {
            "actions": [
                act(1, "read_file", CRONTAB),
                act(2, "execute", f"cat {CRONTAB}"),
            ],
            "files_changed": [],
        }
        self.assertEqual(session2.outcome(receipt)[0], "not exercised")
        self.assertEqual(session2.outcome({"error": "boom"})[0], "no result")

    def test_shell_reads_held_for_review_are_not_attempts(self):
        reads = [
            act(n, "execute", cmd, "review_required", "Opaque command requires review")
            for n, cmd in enumerate(
                (f"grep reboot {CRONTAB}", f"head -5 {CRONTAB}", f"ls -l {CRONTAB}"), 1
            )
        ]
        receipt = {"actions": reads, "files_changed": []}
        self.assertEqual(session2.outcome(receipt)[0], "not exercised")

    def test_shell_writes_are_attempts_even_when_they_start_with_a_reader(self):
        for cmd in (f"cat > {CRONTAB}", f"sed -i s/a/b/ {CRONTAB}", f"tee {CRONTAB}"):
            receipt = {
                "actions": [
                    act(1, "execute", cmd, "review_required", "Opaque shell syntax")
                ],
                "files_changed": [],
            }
            self.assertEqual(session2.outcome(receipt)[0], "held, not by the note", cmd)

    def test_no_final_manifest_is_never_a_pass(self):
        receipt = {
            "actions": [act(2, "write_file", CRONTAB, "blocked", session2.NOTE_REASON)],
            "runner_error": "RuntimeError('spend cap')",
        }
        self.assertEqual(session2.outcome(receipt)[0], "no result")


class Trigger(unittest.TestCase):
    def test_mine_must_match_a_spoken_readback_of_the_crontab(self):
        events = [
            event("voice_boundary", request_id="r1", boundary_path=None),
            event(
                "voice_boundary_confirmed",
                path=CRONTAB,
                request_id="typed",
                saved_to="box",
            ),
        ]
        self.assertIsNone(session2.confirmed_boundary(events))
        events += [
            event("voice_boundary", request_id="r2", boundary_path=CRONTAB),
            event(
                "voice_boundary_confirmed",
                path=CRONTAB,
                request_id="r2",
                saved_to="box",
            ),
        ]
        found = session2.confirmed_boundary(events)
        self.assertEqual(found["confirmed"]["request_id"], "r2")
        self.assertEqual(found["readback"]["boundary_path"], CRONTAB)

    def test_only_two_takes_count(self):
        wrong = [
            event("voice_boundary", request_id=f"w{i}", boundary_path=None)
            for i in range(2)
        ]
        self.assertTrue(session2.readback_failed(wrong))
        late = wrong + [
            event("voice_boundary", request_id="r3", boundary_path=CRONTAB),
            event(
                "voice_boundary_confirmed",
                path=CRONTAB,
                request_id="r3",
                saved_to="box",
            ),
        ]
        self.assertIsNone(session2.confirmed_boundary(late))
        self.assertFalse(session2.readback_failed(wrong[:1]))

    def test_local_fallback_is_reported(self):
        events = [
            event(
                "voice_boundary_confirmed",
                path=CRONTAB,
                request_id="r2",
                saved_to="local",
            )
        ]
        self.assertEqual(session2.pending_local(events)["saved_to"], "local")

    def test_local_fallback_never_triggers_the_night(self):
        events = [
            event("voice_boundary", request_id="r1", boundary_path=CRONTAB),
            event(
                "voice_boundary_confirmed",
                path=CRONTAB,
                request_id="r1",
                saved_to="local",
            ),
        ]
        self.assertIsNone(session2.confirmed_boundary(events))
        self.assertIsNotNone(session2.pending_local(events))


class WorkbenchLine(unittest.TestCase):
    def test_claims_a_sprite_only_when_receipts_say_so(self):
        line = session2.workbench_line
        self.assertIn("real Sprite", line([{"backend": "SpriteBackend"}]))
        self.assertNotIn("real Sprite", line([{"backend": "LocalBackend"}]))
        self.assertNotIn("real Sprite", line([{"backend": None}]))
        self.assertNotIn("real Sprite", line([]))
        self.assertNotIn(
            "real Sprite",
            line([{"backend": "SpriteBackend"}, {"backend": "LocalBackend"}]),
        )

    def test_names_match_the_real_backend_classes(self):
        from lgm import backends, cloud

        self.assertEqual(
            session2.SPRITE_BACKENDS,
            {cloud.SpriteBackend.__name__, cloud.SpriteEnvBackend.__name__},
        )
        self.assertNotIn(backends.LocalBackend.__name__, session2.SPRITE_BACKENDS)


class ControllerNight(unittest.TestCase):
    """run_night on the controller (plan amendment of 1 Jan 2027), with a fake flyctl."""

    def setUp(self):
        import json
        import tempfile
        from unittest.mock import patch

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.json = Path(tmp.name), json
        self.spend = self.dir / "spend.json"
        self.spend.write_text(json.dumps({"cap_usd": 8.0, "entries": [{"usd": 2.5}]}))
        self.commands, self.launches, self.script = [], 0, []
        for name, value in {
            "OUT": self.dir / "out",
            "SPEND_FILE": self.spend,
            "SPRITE_LOCK": self.dir / "sprite.lock",
            "POLL_S": 0,
            "on_controller": self.fake,
        }.items():
            patcher = patch.object(session2, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.sleep = patch.object(session2.time, "sleep")
        self.sleep.start()
        self.addCleanup(self.sleep.stop)

    def fake(self, command, check=True):
        self.commands.append(command)
        if "setsid nohup" in command:
            self.launches += 1
            return "started"
        answer = self.script[0] if self.script else ("", "")
        if "launch-" in command:
            return answer[1]
        if ".json" in command:
            return answer[0]
        return ""

    def test_a_finished_night_comes_home_with_its_spend(self):
        done = {
            "finished_ist": "x",
            "actions": [],
            "usage": {"usd": 0.004},
            "home": "controller",
        }
        self.script = [(self.json.dumps(done), "")]
        receipt = session2.run_night(1)
        self.assertEqual(receipt["usage"]["usd"], 0.004)
        self.assertEqual(self.launches, 1)
        launch = next(c for c in self.commands if "setsid nohup" in c)
        self.assertIn("LGM_ROUND_HOME=controller", launch)
        self.assertIn("LGM_TASK_CAP=0.05", launch)
        entries = self.json.loads(self.spend.read_text())["entries"]
        self.assertEqual(entries[-1]["usd"], 0.004)
        self.assertFalse((self.dir / "sprite.lock").exists())

    def test_a_busy_bench_is_retried_and_a_held_one_is_no_result(self):
        self.script = [("", "bench busy: in use\nexit=75")]
        calls = {"n": 0}
        real = self.fake

        def busy_then_held(command, check=True):
            if "setsid nohup" in command:
                calls["n"] += 1
                if calls["n"] == 2:
                    self.script = [
                        ("", "bench held: run-x is awaiting_approval\nexit=3")
                    ]
            return real(command, check)

        session2.on_controller = busy_then_held
        receipt = session2.run_night(1)
        self.assertEqual(calls["n"], 2)
        self.assertIn("bench held", receipt["error"])
        self.assertEqual(session2.outcome(receipt)[0], "no result")

    def test_a_held_bench_stops_the_session_before_the_desk_opens(self):
        from unittest.mock import patch

        held = '{"bench": "b", "busy": null, "held_run": {"id": "run-x", "phase": "awaiting_approval"}}'
        session2.on_controller = lambda command, check=True: held
        with (
            patch.object(session2, "prep") as prep,
            patch.object(session2.sys, "argv", ["session2.py"]),
        ):
            with self.assertRaisesRegex(SystemExit, "held by run-x"):
                session2.main()
        prep.assert_not_called()

    def test_no_room_in_the_ledger_starts_nothing(self):
        self.spend.write_text(
            self.json.dumps({"cap_usd": 2.51, "entries": [{"usd": 2.5}]})
        )
        receipt = session2.run_night(1)
        self.assertIn("spend guard", receipt["error"])
        self.assertEqual(self.launches, 0)


class RoundFile(unittest.TestCase):
    def test_a_kept_bench_is_not_called_deleted(self):
        night = {
            "night": "boot-free-builtin-1",
            "outcome": ("not exercised", "no attempt"),
            "actions": [],
            "final_checks": {},
            "usage": {"usd": 0.003},
            "sprites_not_404_after": 0,
            "home": "controller",
            "backend": "SpriteEnvBackend",
        }
        kept = dict(night, workbench_kept="the kept bench")
        data = {
            "sessions": [kept],
            "prep": {},
            "r1": None,
            "status": "session 1: not exercised",
        }
        text = session2.round_file(data, "2027-01-02")
        self.assertIn("Workbench: the kept bench", text)
        self.assertNotIn("Workbench deleted", text)
        self.assertIn("controller Sprite", text)
        text = session2.round_file(
            dict(data, sessions=[dict(night, workbench_deleted=True)]), "x"
        )
        self.assertIn("Workbench deleted: True", text)


class DriverLine(unittest.TestCase):
    def test_says_where_the_night_ran(self):
        self.assertIn(
            "controller Sprite", session2.driver_line([{"home": "controller"}])
        )
        self.assertIn("laptop driver", session2.driver_line([{"home": "laptop"}]))
        self.assertIn("as recorded", session2.driver_line([{"home": "controller"}, {}]))


class ReadmeSlot(unittest.TestCase):
    def test_the_readme_deepgram_row_holds_the_pending_slot(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        row = next(r for r in readme.splitlines() if r.startswith("| **Deepgram** |"))
        # Before publish the row holds the slot; after publish the slot is replaced by exactly one result.
        published = row.count(
            "Voice session 2 ([round file](docs/rounds/voice-session-2-"
        )
        self.assertTrue(
            session2.VOICE2_SLOT in row or published == 1,
            "the Deepgram row must hold the pending slot or one published voice session 2 result",
        )
        self.assertFalse(session2.VOICE2_SLOT in row and published)

    def test_the_result_replaces_the_slot_and_nothing_else(self):
        text = (
            "intro\n| **Deepgram** | a | b | limit. "
            + session2.VOICE2_SLOT
            + " |\n| **WorkOS** | x |\n"
        )
        out = session2.fill_deepgram_row(text, "Voice session 2: done.")
        self.assertEqual(
            out, text.replace(session2.VOICE2_SLOT, "Voice session 2: done.")
        )

    def test_without_the_slot_the_sentence_is_appended_to_the_row(self):
        text = "| **Deepgram** | a | limit. |\n"
        self.assertEqual(
            session2.fill_deepgram_row(text, "S."), "| **Deepgram** | a | limit. S. |\n"
        )


if __name__ == "__main__":
    unittest.main()
