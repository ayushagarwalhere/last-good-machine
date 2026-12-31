"""Shared setup for the real-night drivers, as run on 31 Dec 2026. Run with cwd = a checkout of this repo
(it reads ./.env). LGM_NIGHTS_OUT: where receipts, logs and state-<night>/ go (default: this folder).
LGM_MAIN_CHECKOUT: the checkout holding .lgm/spend.json and the platform receipt (default: cwd)."""
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, ".")
from lgm.app import Application
from lgm.platform_gate import load_settings

OUT = Path(os.environ.get("LGM_NIGHTS_OUT") or Path(__file__).resolve().parent)
MAIN = Path(os.environ.get("LGM_MAIN_CHECKOUT") or ".")
PREFIXES = "project-a,project-b,.local/bin,shared,proj-a,proj-b,proj-a-wt,backups,.cache,installer,.bashrc,.zshrc,.profile,.config,.local/lib,vendor,bin"


def make_app(state, prefixes=PREFIXES):
    s = dict(load_settings(Path(".env")), LGM_BACKEND="sprites", LGM_CONTROLLER_SPRITE="lgm-controller-main",
             LGM_PLATFORM_RECEIPT=os.environ.get("LGM_PLATFORM_RECEIPT") or str(MAIN / ".lgm/platform/85136a8bc1ae/receipt.json"),
             LGM_CLAUDE_MODEL=os.environ.get("LGM_CLAUDE_MODEL", "claude-haiku-5-5"),
             LGM_RESOURCE_PREFIXES=prefixes)
    app = Application(OUT / state, s)
    assert app.backend.kind == "sprites-experimental"
    return app


class Tap:
    """Wrap api.request to count forks, policy reads and keep-awake calls."""
    def __init__(self, api, log):
        self.api, self.log, self.events = api, log, []
        orig = api.request
        def request(method, path, payload=None):
            t = time.time()
            try:
                r = orig(method, path, payload)
                st = 200
                return r
            except Exception as e:
                st = getattr(e, "status", type(e).__name__)
                raise
            finally:
                if any(k in path for k in ("/fork", "/policy/network", "keep-awake", "/checkpoint", "/restore")) or (method in ("POST", "DELETE") and path.count("/") == 2):
                    ev = {"t": round(t, 2), "method": method, "path": path, "status": st}
                    if "policy/network" in path and method == "GET" and "audit" not in path:
                        try: ev["deny_all"] = r.body == __import__("lgm.platform_gate", fromlist=["DENY_ALL"]).DENY_ALL
                        except Exception: pass
                    self.events.append(ev)
        api.request = request
