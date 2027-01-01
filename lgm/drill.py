"""Judge-picked drill: a fresh scripted local night with a chosen culprit, then full recovery.

Scripted local simulation, never Sprite evidence. The option id is only used to
build the night; recovery sees the recorded journal and nothing else.
"""

import base64
from pathlib import Path

from . import fixture
from .app import Application
from .common import LGMError, identifier
from .controller import PROJECTS


def rejection(candidate):
    """Plain reason a repair candidate was rejected, from its own lab checks."""
    if candidate.get("reason"):
        return candidate["reason"]
    proposal = candidate["proposal"]
    what = (
        "Putting back " + ".".join(proposal["keys"]) + " in " + proposal["path"]
        if proposal["op"] == "patch_json"
        else ("Isolating " if proposal["op"] == "isolate_shared" else "Restoring ")
        + proposal["path"]
    )
    checks = (candidate.get("verification") or [{}])[-1].get("checks", {})
    failing = [
        check.get("label", PROJECTS[name])
        + " fails ("
        + ", ".join(c["name"] for c in check["cases"] if not c["passed"])
        + ")"
        for name, check in checks.items()
        if not check["passed"]
    ]
    return what + ": " + ("; ".join(failing) if failing else "lab state did not match")


def recover(controller, run_id):
    """Investigate, test both rewinds, verify selective repairs from evidence, then apply or decline."""
    report = controller.investigate(run_id, seconds=600)
    if report["status"] != "reproduced":
        return controller.decline(
            run_id,
            "No stable reproduced culprit ("
            + report["status"]
            + "); nothing was repaired",
        )
    for target in ("start", "last_good"):
        controller.preview_rewind(run_id, target)
    reasons = []
    for proposal in controller.selective_repairs(run_id):
        candidate = controller.verify_repair(run_id, proposal)
        if candidate["status"] == "verified":
            controller.apply(run_id, candidate["id"])
            return controller.load(run_id)
        reasons.append(rejection(candidate))
    return controller.decline(
        run_id,
        "No safe selective repair: "
        + (
            "; ".join(reasons)
            if reasons
            else "the damage is outside the repair primitives"
        ),
    )


def record_night(app, actions, title="Drill night", night="sample"):
    machine = app.backend.create()
    for path, (content, mode) in fixture.initial_files(night).items():
        app.backend.write(
            machine,
            path,
            {"content": base64.b64encode(content.encode()).decode(), "mode": mode},
        )
    run = app.controller.start(
        machine,
        fixture.contracts(False, night),
        ["project-a/app.py"],
        fixture.REPAIR_PATHS,
        title,
        "scripted-local-drill",
    )
    for action in actions:
        app.controller.act(run["id"], action)
    return app.controller.finish(run["id"])


# The mini night's backend name. Application builds nothing for it (the nights' no-token driver is
# LGM_BACKEND=sprites + LGM_SPRITE_DRIVER), so sprite_backend_ready() is False and the mini night refuses.
SPRITE_BACKEND = "sprite-env"


def sprite_backend_ready(root, backend=SPRITE_BACKEND):
    """True only if LGM_BACKEND=<backend> builds a non-local backend here (never the simulator)."""
    try:
        app = Application(Path(root), {"LGM_BACKEND": backend})
    except LGMError:
        return False
    return app.backend.kind != "local-simulation"


def run_drill(root, option_id, backend=None):
    """Build a fresh night with the chosen culprit and recover it. Returns the run.

    backend=None is the local sample; any other LGM_BACKEND name must give a non-local
    backend, or the drill refuses rather than label a local run as Sprites."""
    actions = fixture.actions(option_id)  # raises ValueError for unknown ids
    # A fresh directory per drill: earlier drills' guards must not block this night.
    app = Application(
        Path(root) / identifier("drill"), {"LGM_BACKEND": backend} if backend else None
    )
    if backend and app.backend.kind == "local-simulation":
        raise LGMError(f"The {backend} backend is not available on this desk")
    run = record_night(app, actions)
    if run["phase"] == "regression":
        run = recover(app.controller, run["id"])
    run["drill"] = {"option": option_id}
    return run
