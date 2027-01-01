"""Guard a real Claude Code session (`claude -p`) on the bench Sprite.

Why this design, not a stream or a fire-and-forget spool:
  * The bench is deny-all and has no Fly token, so a hook cannot call the
    controller. The controller has to drive the bench through Sprites exec.
  * Exec is request/response (stream False, ~90 s gateway limit), so reading
    `--output-format stream-json` only shows tool_use events after the whole
    run: checkpoints would be taken after the fact, not after each call.
  * So the PreToolUse hook (hooks/gate.py) answers "defer" for every
    machine-changing call. Claude Code ends the turn with stop_reason
    "tool_deferred" (code.claude.com/docs/en/hooks, "Defer a tool call for
    later"). The controller journals the call through the normal
    Controller.act (guards, manifest diff, checkpoint), writes an allow/deny
    decision file and resumes with `claude -p --resume`. The resumed run
    executes exactly that call, the PostToolUse hook (hooks/record.py) spools
    its result, and the next machine-changing call defers again. Nothing else
    can change the machine between a call and its checkpoint.
Idea seen in elves internal/fix/fix.go and elf-on-the-rack agent/ghost/run.py
(headless claude -p in a Sprite); the per-call defer/checkpoint loop is ours.
"""

import base64
import json
from pathlib import Path

from .common import LGMError, now, relative_path
from .controller import repeats
from .sprites import ARGS_TOTAL, split_arg

HOOKS = Path(__file__).parent / "hooks"
EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
MATCH_CHANGES = "Bash|Write|Edit|MultiEdit|NotebookEdit"


def hook(script):
    return [
        {
            "type": "command",
            "command": f'python3 "$HOME/.lgm/cc/{script}"',
            "timeout": 30,
        }
    ]


# PreToolUse matches every tool ("*"), not only Bash: an unknown or new tool is
# deferred to the controller instead of slipping past the journal (fail closed).
SETTINGS = {
    "hooks": {
        "PreToolUse": [{"matcher": "*", "hooks": hook("gate.py")}],
        "PostToolUse": [{"matcher": MATCH_CHANGES, "hooks": hook("record.py")}],
        "PostToolUseFailure": [{"matcher": MATCH_CHANGES, "hooks": hook("record.py")}],
    }
}


class SpriteBench:
    """Runs hooks/bench_step.py on the bench through the backend's Sprites exec."""

    def __init__(
        self,
        api,
        machine,
        model,
        connection_id,
        query="anthropic",
        timeout_s=75,
        budget_usd=0.5,
    ):
        if not model or not connection_id:
            raise LGMError(
                "Set LGM_CLAUDE_CODE_MODEL and LGM_CLAUDE_CODE_CONNECTION_ID"
            )
        self.api, self.machine = api, machine
        self.fixed = {
            "model": model,
            "connection_id": connection_id,
            "query": query,
            "timeout_s": timeout_s,
            "budget_usd": budget_usd,
        }
        self.code = (HOOKS / "bench_step.py").read_text(encoding="utf-8")

    def call(self, request):
        encoded = base64.b64encode(json.dumps(request).encode()).decode()
        if len(encoded) > ARGS_TOTAL:
            raise LGMError("Bench step request is too large")
        result = self.api.exec_python(
            self.machine,
            self.code,
            *split_arg(encoded),
            max_output_bytes=1600000,
            # Under the ~90 s connector gateway limit; claude itself stops at timeout_s.
            timeout_ms=(self.fixed["timeout_s"] + 8) * 1000,
        )
        if result.get("bench_error"):
            raise LGMError("Claude Code bench step failed: " + result["bench_error"])
        return result

    def install(self):
        files = {".claude/settings.json": json.dumps(SETTINGS, indent=2) + "\n"}
        for name in ("gate.py", "record.py"):
            files[".lgm/cc/" + name] = (HOOKS / name).read_text(encoding="utf-8")
        return self.call({"op": "install", "files": files})

    def step(self, session_id=None, prompt=None, decision=None):
        return self.call(
            dict(
                self.fixed,
                op="step",
                session_id=session_id,
                prompt=prompt,
                decision=decision,
            )
        )


class ReplayBackend:
    """Controller.act sees the real backend, except that perform() on the live
    bench releases the deferred call, and lab replays rerun the recorded tool."""

    def __init__(self, inner, runner):
        self.inner, self.runner = inner, runner

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def perform(self, machine, action):
        pending = self.runner.pending
        if (
            machine == self.runner.machine
            and pending
            and action.get("tool_use_id") == pending["id"]
        ):
            return self.runner.release(action)
        if action.get("kind") == "claude_bash":
            return self.runner.replay_shell(machine, action["command"])
        # Write/Edit replay as the file the tool produced (release() records it).
        return self.inner.perform(machine, action)


class ClaudeCodeRunner:
    def __init__(
        self,
        controller,
        bench,
        repair_model=None,
        retrieval=None,
        require_isolated=True,
    ):
        from .controller import Controller

        self.bench, self.repair_model, self.retrieval = bench, repair_model, retrieval
        self.require_isolated = require_isolated
        self.inner, self.store = controller.backend, controller.store
        self.controller = Controller(
            controller.store, ReplayBackend(controller.backend, self), controller.memory
        )
        self.controller.owner_note = controller.owner_note
        self.run_id = self.machine = self.pending = self.final = self.session_id = None
        self.home, self.digest = "", None

    # --- session state ----------------------------------------------------
    def save_state(self, run_id):
        self.store.put(
            "claude-code-session",
            run_id,
            {
                "session_id": self.session_id,
                "pending": self.pending,
                "home": self.home,
                "digest": self.digest,
                "machine": self.machine,
                "at": now(),
            },
        )

    def absorb(self, run_id, step, released=None):
        if step.get("digest") != self.digest:
            raise LGMError(
                "Claude Code hooks or settings changed on the bench; refusing to continue"
            )
        if any(r.get("tool_use_id") != released for r in step.get("spool", [])):
            raise LGMError("A machine-changing tool ran without being journaled first")
        result = step.get("result", {})
        self.session_id = result.get("session_id") or self.session_id
        self.store.event(
            run_id,
            "claude_code_step",
            {
                "result": result,
                "text": step.get("text", ""),
                "spool": step.get("spool", []),
                "exit_code": step.get("exit_code"),
                "created_at": now(),
            },
        )
        self.pending = self.final = None
        if result.get("stop_reason") == "tool_deferred" and result.get(
            "deferred_tool_use"
        ):
            self.pending = result["deferred_tool_use"]
        elif (
            result.get("type") == "result"
            and not result.get("is_error")
            and result.get("stop_reason") != "tool_deferred_unavailable"
        ):
            self.final = result
        else:
            raise LGMError(
                "Claude Code stopped without a usable result: "
                + str(result.get("subtype") or step.get("stderr") or "no output")[:300]
            )
        self.save_state(run_id)
        return step

    # --- one deferred call ------------------------------------------------
    def to_action(self, call):
        name, data = call.get("name"), call.get("input") or {}
        base = {"tool_use_id": call["id"], "tool": name}
        if name == "Bash":
            command = data.get("command", "")
            if data.get("run_in_background"):
                return (
                    None,
                    "LGM: background processes cannot be journaled; run it in the foreground",
                )
            if ".claude" in command or ".lgm" in command:
                return None, "LGM: the hook and journal files are off limits"
            return dict(base, kind="claude_bash", command=command), None
        if name in EDIT_TOOLS:
            raw = str(data.get("file_path") or data.get("notebook_path") or "")
            path = raw.removeprefix(self.home.rstrip("/") + "/") if self.home else raw
            try:
                path = relative_path(path)
                if ".claude" in path.split("/"):
                    raise LGMError("hook settings")
                if hasattr(self.inner, "scoped"):
                    self.inner.scoped(path)
            except LGMError as error:
                return None, f"LGM: {raw} is outside the journaled workspace ({error})"
            action = dict(base, kind="write_file", path=path)
            if name == "Write":
                action["content"] = data.get("content", "")
            return action, None
        return None, f"LGM: {name} is not a journaled tool here"

    def release(self, action):
        """Called by Controller.act between its before- and after-manifest."""
        tool_use_id = action["tool_use_id"]
        step = self.absorb(
            self.run_id,
            self.bench.step(
                self.session_id,
                decision={
                    "id": tool_use_id,
                    "decision": "allow",
                    "reason": "LGM journaled this call",
                },
            ),
            tool_use_id,
        )
        record = next(
            (r for r in step.get("spool", []) if r.get("tool_use_id") == tool_use_id),
            None,
        )
        if record is None:
            return {
                "exit_status": 1,
                "stdout": "",
                "stderr": "No PostToolUse record: the call did not run",
            }
        if (
            action.get("kind") == "write_file"
            and action.get("tool") != "Write"
            and not record["failed"]
        ):
            blob = self.inner.read(self.machine, action["path"])
            if blob:
                action["content"] = base64.b64decode(blob["content"]).decode(
                    "utf-8", errors="replace"
                )
        return {
            "exit_status": 1 if record["failed"] else 0,
            "stdout": record["response"][:32768],
            "stderr": "",
        }

    def replay_shell(self, machine, command):
        api = getattr(self.inner, "api", None)
        if api is None:
            raise LGMError("Shell replay needs a Sprite lab")
        # Labs are deny-all, disposable forks: the recorded command runs as recorded.
        code = (
            "import json,subprocess,sys,pathlib;p=subprocess.run(['bash','-c',sys.argv[1]],"
            "cwd=pathlib.Path.home(),capture_output=True,text=True,timeout=60);"
            "print(json.dumps({'exit_status':p.returncode,'stdout':p.stdout[-32768:],'stderr':p.stderr[-4000:]}))"
        )
        return api.exec_python(machine, code, command, timeout_ms=70000)

    def decide(self, run_id, call, reason):
        self.absorb(
            run_id,
            self.bench.step(
                self.session_id,
                decision={"id": call["id"], "decision": "deny", "reason": reason},
            ),
        )

    def similar(self, run, action):
        if not self.retrieval or action["kind"] != "claude_bash":
            return []
        try:
            found = self.retrieval.search(action["command"], self.inner.kind)
            # search() returns a report dict; only hits above the cutoff count (a 31 Dec smoke
            # sent a no-match report to review because a non-empty dict is truthy).
            return (found.get("results") or []) if isinstance(found, dict) else found
        except Exception as error:  # similarity never blocks, not even by failing
            self.store.event(
                run["id"], "similarity_unavailable", {"error": type(error).__name__}
            )
            return []

    # --- the session --------------------------------------------------------
    def run(self, run_id, task, max_steps=60):
        self.check(run_id)
        installed = self.bench.install()
        self.home, self.digest = installed["home"], installed["digest"]
        self.store.event(
            run_id,
            "agent_task",
            {"task": task, "harness": "claude-code", "created_at": now()},
        )
        return self.loop(run_id, max_steps, prompt=task)

    def approve(self, run_id, override_reason, max_steps=60):
        """A human releases a call paused for review (guard or similar incident)."""
        self.check(run_id)
        state = self.store.get("claude-code-session", run_id)
        self.session_id, self.pending = state["session_id"], state["pending"]
        self.home, self.digest = state["home"], state["digest"]
        return self.loop(run_id, max_steps, override=override_reason)

    def check(self, run_id):
        run = self.controller.load(run_id)
        if self.require_isolated and not self.inner.supports_agent:
            raise LGMError("Claude Code runs only on the isolated Sprite bench")
        if run["phase"] != "recording":
            raise LGMError("Claude Code needs a recording session")
        self.run_id, self.machine = run_id, run["machine"]
        return run

    def loop(self, run_id, max_steps, prompt=None, override=None):
        try:
            if prompt is not None:
                self.absorb(run_id, self.bench.step(prompt=prompt))
            for _ in range(max_steps):
                if self.final:
                    return self.complete(run_id)
                call = self.pending
                action, reason = self.to_action(call)
                if action is None:
                    self.decide(run_id, call, reason)
                    continue
                hits = (
                    []
                    if override
                    else self.similar(self.controller.load(run_id), action)
                )
                if hits:
                    # Review, never block: the call stays deferred until a human approves.
                    self.store.event(
                        run_id,
                        "claude_code_review",
                        {"call": call, "similar": hits, "created_at": now()},
                    )
                    return {
                        "status": "review_required",
                        "reason": "Similar to a past incident",
                        "similar": hits,
                        "call": call,
                    }
                record = self.controller.act(run_id, action, override)
                override = None
                if record["status"] == "blocked":
                    self.decide(
                        run_id,
                        call,
                        "LGM guard blocked this: " + record["guard"]["reason"],
                    )
                elif record["status"] == "review_required":
                    return {
                        "status": "review_required",
                        "reason": record["guard"]["reason"],
                        "call": call,
                        "action": record,
                    }
            raise LGMError("Claude Code step budget exhausted")
        except Exception:
            run = self.store.get("run", run_id)
            if run["phase"] == "recording":
                run["phase"] = "incomplete"
                run["warnings"].append(
                    "Claude Code session interrupted; no completion claim"
                )
                self.controller.save(run)
            raise

    def complete(self, run_id):
        # Same tail as agent.Runner, through the replay-aware controller.
        completed = self.controller.finish(run_id)
        if completed["phase"] != "regression":
            return completed
        diagnosis = self.controller.investigate(run_id)
        if diagnosis["status"] == "reproduced" and self.repair_model:
            for _ in range(3):
                current = self.controller.load(run_id)
                if len(current["proposals"]) >= 3:
                    break
                proposal = self.repair_model.repair(current)
                if repeats(current, proposal):
                    break  # a repeat would only use up the proposal limit
                candidate = self.controller.verify_repair(run_id, proposal)
                if candidate["status"] == "verified":
                    break
        return self.controller.load(run_id)


def runner_for(app, controller):
    """LGM_RUNNER=claude-code|builtin (default builtin, the home-made 4-tool runner)."""
    choice = app.settings.get("LGM_RUNNER", "builtin")
    if choice == "builtin":
        from .agent import Runner

        if not app.claude:
            raise LGMError("Configure the Claude controller connector and model first")
        return Runner(controller, app.claude)
    if choice != "claude-code":
        raise LGMError("LGM_RUNNER must be claude-code or builtin")
    api = getattr(controller.backend, "api", None)
    if api is None:
        raise LGMError("LGM_RUNNER=claude-code needs LGM_BACKEND=sprites")
    settings = app.settings

    class Bound:
        def run(self, run_id, task):
            bench = SpriteBench(
                api,
                controller.load(run_id)["machine"],
                settings.get("LGM_CLAUDE_CODE_MODEL", "claude-haiku-5-5"),
                settings.get("LGM_CLAUDE_CODE_CONNECTION_ID", ""),
                settings.get("LGM_CLAUDE_CODE_QUERY", "anthropic"),
                budget_usd=float(
                    settings.get("LGM_CLAUDE_CODE_STEP_BUDGET_USD", "0.5")
                ),
            )
            return ClaudeCodeRunner(controller, bench, app.claude, app.retrieval).run(
                run_id, task
            )

    return Bound()
