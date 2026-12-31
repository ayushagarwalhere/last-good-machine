"""Claude Code runner: fake bench (no Sprites, no API), real hook scripts."""

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from lgm import fixture
from lgm.app import Application
from lgm.claude_code import HOOKS, SETTINGS, ClaudeCodeRunner
from lgm.common import LGMError
from lgm.controller import Controller
from lgm.guards import ROOT, assess, shell_paths

HOME = "/home/sprite"
GUARD = {
    "id": "guard-1",
    "incident_id": "incident-1",
    "status": "active",
    "resource": "project-b/data",
    "project": "your Monday sales report",
}


class Memory:
    def __init__(self, guards=()):
        self.state = {"guards": list(guards), "stale": False, "source": "test"}

    def refresh(self):
        return self.state

    def cached(self):
        return self.state


class FakeBench:
    """Stands in for `claude -p` + hooks: each call defers, runs only once allowed."""

    def __init__(self, backend, machine, calls, stray=False):
        self.backend, self.machine, self.calls, self.stray = (
            backend,
            machine,
            list(calls),
            stray,
        )
        self.decisions, self.steps = [], 0

    def install(self):
        return {"home": HOME, "digest": "d"}

    def deferred(self):
        if not self.calls:
            return {
                "result": {"type": "result", "subtype": "success", "session_id": "s1"},
                "spool": [],
                "digest": "d",
            }
        call = self.calls[0]
        return {
            "result": {
                "type": "result",
                "stop_reason": "tool_deferred",
                "session_id": "s1",
                "deferred_tool_use": {
                    "id": call["id"],
                    "name": call["name"],
                    "input": call["input"],
                },
            },
            "spool": [],
            "digest": "d",
        }

    def step(self, session_id=None, prompt=None, decision=None):
        self.steps += 1
        spool = []
        if decision:
            self.decisions.append(decision)
            call = self.calls.pop(0)
            assert call["id"] == decision["id"]
            if decision["decision"] == "allow":
                call["effect"](self)
                spool.append(
                    {
                        "tool_use_id": call["id"],
                        "tool_name": call["name"],
                        "response": "{}",
                        "failed": False,
                    }
                )
        if self.stray:
            spool.append(
                {"tool_use_id": "toolu_sneaky", "response": "", "failed": False}
            )
        step = self.deferred()
        step["spool"] = spool
        return step

    def put(self, path, text):
        self.backend.write(
            self.machine,
            path,
            {"content": base64.b64encode(text.encode()).decode(), "mode": 0o644},
        )


def text(backend, machine, path):
    blob = backend.read(machine, path)
    return None if blob is None else base64.b64decode(blob["content"]).decode()


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = Application(Path(self.temp.name))

    def tearDown(self):
        self.temp.cleanup()

    def start(self, guards=()):
        controller = Controller(self.app.store, self.app.backend, Memory(guards))
        machine = self.app.backend.create()
        for path, (content, mode) in fixture.initial_files("sample").items():
            self.app.backend.write(
                machine,
                path,
                {"content": base64.b64encode(content.encode()).decode(), "mode": mode},
            )
        run = controller.start(
            machine,
            fixture.contracts(False),
            ["project-a/app.py"],
            fixture.REPAIR_PATHS,
            "Claude Code test",
            "scripted-local-fixture",
        )
        return controller, run

    def test_one_journal_action_and_one_checkpoint_per_tool_call(self):
        controller, run = self.start()
        calls = [
            {
                "id": "toolu_1",
                "name": "Write",
                "input": {"file_path": HOME + "/project-a/NOTES.md", "content": "hi\n"},
                "effect": lambda b: b.put("project-a/NOTES.md", "hi\n"),
            },
            {
                "id": "toolu_2",
                "name": "Bash",
                "input": {"command": "echo x > project-a/x.txt"},
                "effect": lambda b: b.put("project-a/x.txt", "x\n"),
            },
            {
                "id": "toolu_3",
                "name": "Edit",
                "input": {
                    "file_path": HOME + "/project-a/NOTES.md",
                    "old_string": "hi",
                    "new_string": "ho",
                },
                "effect": lambda b: b.put("project-a/NOTES.md", "ho\n"),
            },
        ]
        bench = FakeBench(self.app.backend, run["machine"], calls)
        done = ClaudeCodeRunner(controller, bench, require_isolated=False).run(
            run["id"], "add notes"
        )
        self.assertIn(done["phase"], {"healthy", "task_failed", "regression"})
        actions = done["actions"]
        self.assertEqual(
            [a["input"]["tool_use_id"] for a in actions],
            ["toolu_1", "toolu_2", "toolu_3"],
        )
        self.assertTrue(
            all(a["status"] == "complete" and a["checkpoint"] for a in actions)
        )
        self.assertEqual(len({a["checkpoint"] for a in actions}), 3)
        self.assertEqual(
            [s["action_id"] for s in done["states"]],
            [None] + [a["id"] for a in actions],
        )
        self.assertEqual(actions[1]["write_set"], ["project-a/x.txt"])
        self.assertEqual(actions[1]["input"]["kind"], "claude_bash")
        # An Edit is journaled with the file it produced, so a lab can replay it.
        self.assertEqual(actions[2]["input"]["content"], "ho\n")
        self.assertEqual([d["decision"] for d in bench.decisions], ["allow"] * 3)

    def test_guarded_path_is_denied_before_it_runs(self):
        controller, run = self.start([GUARD])
        before = text(self.app.backend, run["machine"], "project-b/data/sales.csv")
        calls = [
            {
                "id": "toolu_rm",
                "name": "Bash",
                "input": {"command": "rm -rf ~/project-b/data"},
                "effect": lambda b: self.fail("a denied call ran"),
            }
        ]
        bench = FakeBench(self.app.backend, run["machine"], calls)
        done = ClaudeCodeRunner(controller, bench, require_isolated=False).run(
            run["id"], "free disk space"
        )
        self.assertEqual(bench.decisions[0]["decision"], "deny")
        self.assertIn("project-b/data", bench.decisions[0]["reason"])
        self.assertEqual(done["actions"][0]["status"], "blocked")
        self.assertNotIn("checkpoint", done["actions"][0])
        self.assertEqual(
            text(self.app.backend, run["machine"], "project-b/data/sales.csv"), before
        )

    def test_unjournaled_tool_run_stops_the_session(self):
        controller, run = self.start()
        calls = [
            {
                "id": "toolu_1",
                "name": "Bash",
                "input": {"command": "true"},
                "effect": lambda b: None,
            }
        ]
        bench = FakeBench(self.app.backend, run["machine"], calls, stray=True)
        with self.assertRaises(LGMError):
            ClaudeCodeRunner(controller, bench, require_isolated=False).run(
                run["id"], "x"
            )
        self.assertEqual(self.app.store.get("run", run["id"])["phase"], "incomplete")

    def test_hook_files_and_out_of_scope_writes_are_denied(self):
        controller, run = self.start()
        calls = [
            {
                "id": "toolu_a",
                "name": "Bash",
                "input": {"command": "rm ~/.claude/settings.json"},
                "effect": lambda b: self.fail(),
            },
            {
                "id": "toolu_b",
                "name": "Write",
                "input": {"file_path": "/etc/passwd", "content": ""},
                "effect": lambda b: self.fail(),
            },
            {
                "id": "toolu_c",
                "name": "Bash",
                "input": {"command": "sleep 99", "run_in_background": True},
                "effect": lambda b: self.fail(),
            },
        ]
        bench = FakeBench(self.app.backend, run["machine"], calls)
        done = ClaudeCodeRunner(controller, bench, require_isolated=False).run(
            run["id"], "x"
        )
        self.assertEqual([d["decision"] for d in bench.decisions], ["deny"] * 3)
        self.assertEqual(done["actions"], [])

    def test_similar_incident_pauses_for_review_never_blocks(self):
        controller, run = self.start()

        class Retrieval:
            def search(self, query, environment=None):
                return [{"id": "incident-9", "score": 0.8}]

        calls = [
            {
                "id": "toolu_1",
                "name": "Bash",
                "input": {"command": "echo x > project-a/x.txt"},
                "effect": lambda b: b.put("project-a/x.txt", "x\n"),
            }
        ]
        bench = FakeBench(self.app.backend, run["machine"], calls)
        runner = ClaudeCodeRunner(
            controller, bench, retrieval=Retrieval(), require_isolated=False
        )
        paused = runner.run(run["id"], "x")
        self.assertEqual(paused["status"], "review_required")
        self.assertEqual(bench.decisions, [])
        resumed = ClaudeCodeRunner(
            controller, bench, retrieval=Retrieval(), require_isolated=False
        )
        done = resumed.approve(run["id"], "Owner checked: writes only project-a")
        self.assertEqual(
            done["actions"][0]["human_override"], "Owner checked: writes only project-a"
        )
        self.assertEqual(done["actions"][0]["status"], "complete")

    def test_a_no_match_report_does_not_pause(self):
        controller, run = self.start()

        class Retrieval:
            def search(self, query, environment=None):
                return {"results": [], "no_match": True, "rejected": [{"id": "i"}]}

        calls = [
            {
                "id": "toolu_1",
                "name": "Bash",
                "input": {"command": "echo x > project-a/x.txt"},
                "effect": lambda b: b.put("project-a/x.txt", "x\n"),
            }
        ]
        bench = FakeBench(self.app.backend, run["machine"], calls)
        done = ClaudeCodeRunner(
            controller, bench, retrieval=Retrieval(), require_isolated=False
        ).run(run["id"], "x")
        self.assertNotEqual(done.get("status"), "review_required")
        self.assertEqual(done["actions"][0]["status"], "complete")


class GuardTests(unittest.TestCase):
    def test_shell_paths(self):
        self.assertIn("shared/data", shell_paths("rm -rf ~/shared/data/"))
        self.assertIn(
            "shared/data/x",
            shell_paths("cd /tmp && cat /home/sprite/shared/data/x | wc"),
        )
        self.assertIn(ROOT, shell_paths("cd ~ && rm -rf *"))
        self.assertNotIn(ROOT, shell_paths("ls -la ."))

    def test_claude_bash_assess(self):
        guards = [dict(GUARD)]
        self.assertEqual(
            assess(
                {"kind": "claude_bash", "command": "pytest -q project-a | tail"}, guards
            )["decision"],
            "allow",
        )
        self.assertEqual(
            assess({"kind": "claude_bash", "command": "rm -rf project-b"}, guards)[
                "decision"
            ],
            "block",
        )
        self.assertEqual(
            assess({"kind": "claude_bash", "command": "find . -delete"}, guards)[
                "decision"
            ],
            "block",
        )
        self.assertEqual(
            assess({"kind": "claude_bash", "command": "echo 'open"}, guards)[
                "decision"
            ],
            "review",
        )


class HookScriptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.state = Path(self.temp.name)
        for name in ("gate.py", "record.py"):
            shutil.copy(HOOKS / name, self.state / name)

    def tearDown(self):
        self.temp.cleanup()

    def hook(self, name, event):
        return subprocess.run(
            [sys.executable, str(self.state / name)],
            input=json.dumps(event),
            capture_output=True,
            text=True,
            timeout=30,
        )

    def decision(self, process):
        return json.loads(process.stdout)["hookSpecificOutput"]["permissionDecision"]

    def test_gate_defers_then_follows_the_controller(self):
        event = {
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "rm x"},
            "tool_use_id": "toolu_1",
        }
        self.assertEqual(self.decision(self.hook("gate.py", event)), "defer")
        (self.state / "decisions").mkdir()
        (self.state / "decisions" / "toolu_1.json").write_text(
            json.dumps({"decision": "deny", "reason": "guarded"})
        )
        out = json.loads(self.hook("gate.py", event).stdout)["hookSpecificOutput"]
        self.assertEqual(
            (out["permissionDecision"], out["permissionDecisionReason"]),
            ("deny", "guarded"),
        )
        self.assertEqual(self.hook("gate.py", dict(event, tool_name="Read")).stdout, "")
        self.assertEqual(
            self.hook("gate.py", dict(event, tool_use_id="../x")).stdout
            and self.decision(self.hook("gate.py", dict(event, tool_use_id="../x"))),
            "deny",
        )

    def test_gate_fails_closed(self):
        process = subprocess.run(
            [sys.executable, str(self.state / "gate.py")],
            input="not json",
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(process.returncode, 2)

    def test_record_spools_one_line(self):
        self.hook(
            "record.py",
            {
                "hook_event_name": "PostToolUse",
                "tool_name": "Bash",
                "tool_use_id": "toolu_1",
                "tool_input": {"command": "ls"},
                "tool_response": {"stdout": "a", "stderr": ""},
                "session_id": "s",
                "cwd": HOME,
            },
        )
        lines = (self.state / "spool.jsonl").read_text().splitlines()
        self.assertEqual(len(lines), 1)
        record = json.loads(lines[0])
        self.assertEqual((record["tool_use_id"], record["failed"]), ("toolu_1", False))

    def test_bench_install_writes_settings_and_hooks(self):
        files = {".claude/settings.json": json.dumps(SETTINGS)}
        for name in ("gate.py", "record.py"):
            files[".lgm/cc/" + name] = (HOOKS / name).read_text(encoding="utf-8")
        request = base64.b64encode(
            json.dumps({"op": "install", "files": files}).encode()
        ).decode()
        env = dict(os.environ, HOME=self.temp.name, USERPROFILE=self.temp.name)
        out = json.loads(
            subprocess.run(
                [sys.executable, str(HOOKS / "bench_step.py"), request],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            ).stdout
        )
        self.assertEqual(len(out["digest"]), 64)
        settings = json.loads((self.state / ".claude" / "settings.json").read_text())
        self.assertEqual(settings["hooks"]["PreToolUse"][0]["matcher"], "*")
        self.assertTrue((self.state / ".lgm" / "cc" / "decisions").is_dir())


if __name__ == "__main__":
    unittest.main()


class BenchConnectorIsolation(unittest.TestCase):
    """The bench may see exactly the granted model connector; a lab sees none; memory never."""

    def check(self, result, allowed=frozenset()):
        from types import SimpleNamespace

        from lgm.cloud import SpriteBackend

        backend = SpriteBackend.__new__(SpriteBackend)
        backend.api = SimpleNamespace(exec_python=lambda *a, **k: result)
        return backend.isolation("lgm-workbench-x", allowed)

    def test_rules(self):
        anthropic = {
            "memory_connectors_accessible": False,
            "accessible_connector_count": 1,
            "accessible_providers": ["anthropic"],
        }
        self.assertEqual(self.check(anthropic, {"anthropic"}), ["anthropic"])
        with self.assertRaises(LGMError):
            self.check(anthropic)  # a lab: nothing allowed
        with self.assertRaises(LGMError):
            self.check(
                dict(anthropic, memory_connectors_accessible=True), {"anthropic"}
            )
        with self.assertRaises(LGMError):
            self.check(dict(anthropic, accessible_providers=[]), {"anthropic"})
        self.assertEqual(
            self.check(
                {"memory_connectors_accessible": False, "accessible_connector_count": 0}
            ),
            [],
        )
