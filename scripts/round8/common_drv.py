"""Shared setup for round 8, a copy of scripts/round7/common_drv.py, unchanged (round 8's LGM_ENV_FILE:
.lgm/round8/desk.env, a copy of round 6's desk env).

Round 7 text: shared setup for round 7 (1 Jan 2027), copied from scripts/round6/common_drv.py; the only change:
the laptop home reads LGM_ENV_FILE (round 7: .lgm/round7/desk.env, a copy of round 6's desk env).

Round 6 text, unchanged: shared setup for round 6 (1 Jan 2027). Two homes, chosen by LGM_ROUND_HOME:

  sprite : runs ON the controller Sprite (lgm-controller-main), started by a Sprites automation.
           Settings come from the controller env file; the Sprites control plane goes through the
           controller-only `sprites-api` Custom API connector; no token is on the Sprite.
  laptop : the desktop driver, as for the 30 nights before (fallback, labelled as such).

LGM_NIGHTS_OUT: where receipts, logs and the shared state go. LGM_SPEND: the spend ledger.
Derived from scripts/real_nights_driver/common_drv.py (as run on 31 Dec)."""
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, ".")
from lgm.app import Application
from lgm.cloud import SpriteBackend
from lgm.platform_gate import load_settings

HOME = os.environ.get("LGM_ROUND_HOME", "laptop")
OUT = Path(os.environ.get("LGM_NIGHTS_OUT") or Path(__file__).resolve().parent)
SPEND = Path(os.environ.get("LGM_SPEND") or ".lgm/spend.json")
MAIN = Path(os.environ.get("LGM_MAIN_CHECKOUT") or ".")
PREFIXES = "project-a,project-b,.local/bin,shared,proj-a,proj-b,proj-a-wt,backups,.cache,installer,.bashrc,.zshrc,.profile,.config,.local/lib,vendor,bin"


def make_app(state, prefixes=PREFIXES):
    if HOME == "sprite":
        s = dict(load_settings(Path("/home/sprite/lgm-controller.env")), LGM_BACKEND="sprites", LGM_CONTROLLER_LOCAL="1",
                 LGM_PLATFORM_RECEIPT="/home/sprite/.lgm/platform-receipt.json")
    else:
        s = dict(load_settings(Path(os.environ.get("LGM_ENV_FILE") or ".env")), LGM_BACKEND="sprites",
                 LGM_PLATFORM_RECEIPT=os.environ.get("LGM_PLATFORM_RECEIPT") or str(MAIN / ".lgm/platform/85136a8bc1ae/receipt.json"))
    s.update(LGM_CONTROLLER_SPRITE="lgm-controller-main", LGM_CLAUDE_MODEL="claude-haiku-5-5", LGM_RESOURCE_PREFIXES=prefixes)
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
                    self.events.append({"t": round(t, 2), "method": method, "path": path, "status": st})
        api.request = request
