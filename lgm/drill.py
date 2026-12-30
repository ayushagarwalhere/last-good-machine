"""Judge-picked drill: a fresh scripted local night with a chosen culprit, then full recovery.

Scripted local simulation, never Sprite evidence. The option id is only used to
build the night; recovery sees the recorded journal and nothing else.
"""

import base64
from pathlib import Path

from . import fixture
from .app import Application
from .common import identifier


def recover(controller, run_id):
    """Investigate, test both rewinds, verify selective repairs from evidence, then apply or decline."""
    report = controller.investigate(run_id, seconds=600)
    if report["status"] != "reproduced":
        return controller.decline(
            run_id,
            "No stable reproduced culprit (" + report["status"] + "); nothing was repaired",
        )
    for target in ("start", "last_good"):
        controller.preview_rewind(run_id, target)
    reasons = []
    for proposal in controller.selective_repairs(run_id):
        candidate = controller.verify_repair(run_id, proposal)
        if candidate["status"] == "verified":
            controller.apply(run_id, candidate["id"])
            return controller.load(run_id)
        reasons.append(candidate.get("reason") or proposal["op"] + " failed verification")
    return controller.decline(
        run_id,
        "No safe selective repair: "
        + ("; ".join(reasons) if reasons else "the damage is outside the repair primitives"),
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
        fixture.contracts(False),
        ["project-a/app.py"],
        fixture.REPAIR_PATHS,
        title,
        "scripted-local-drill",
    )
    for action in actions:
        app.controller.act(run["id"], action)
    return app.controller.finish(run["id"])


def run_drill(root, option_id):
    """Build a fresh local night with the chosen culprit and recover it. Returns the run."""
    actions = fixture.actions(option_id)  # raises ValueError for unknown ids
    # A fresh directory per drill: earlier drills' guards must not block this night.
    app = Application(Path(root) / identifier("drill"))
    run = record_night(app, actions)
    if run["phase"] == "regression":
        run = recover(app.controller, run["id"])
    run["drill"] = {"option": option_id}
    return run
