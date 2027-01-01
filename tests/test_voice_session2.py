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


if __name__ == "__main__":
    unittest.main()
