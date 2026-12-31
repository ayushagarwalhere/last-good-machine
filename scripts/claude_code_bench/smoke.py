"""Claude Code on a bench Sprite, one night, from the desktop driver (31 Dec 2026, A3 smoke, not pre-registered).

Same flow as scripts/real_nights_driver/night.py with cell claude-code. Two differences:
the bench may see exactly the Anthropic connector (granted by name prefix lgm-workbench-),
and repairs come from the journal only (the controller has no model connector during this smoke).
Usage, cwd = repo: python scripts/claude_code_bench/smoke.py NIGHT ATTEMPT
"""
import runpy
import sys
from pathlib import Path

sys.path.insert(0, ".")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "real_nights_driver"))
from lgm import claude_code  # noqa: E402
from lgm.cloud import SpriteBackend  # noqa: E402

SpriteBackend.bench_connectors = frozenset({"anthropic"})
original = claude_code.ClaudeCodeRunner.__init__


def no_model_repairs(self, controller, bench, repair_model=None, retrieval=None, **kw):
    original(self, controller, bench, None, retrieval, **kw)


claude_code.ClaudeCodeRunner.__init__ = no_model_repairs
sys.argv = ["night.py", sys.argv[1], sys.argv[2], "claude-code"]
runpy.run_path(str(Path(__file__).resolve().parent.parent / "real_nights_driver" / "night.py"), run_name="__main__")
