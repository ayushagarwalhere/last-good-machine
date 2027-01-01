"""One-line descriptions and worked examples for every `lgm` command's --help."""

import argparse

# prog -> (what it does, example command lines). tests/test_doctor_help.py checks every parser is here.
HELP = {
    "lgm": (
        "Last Good Machine: catch an agent's collateral damage, find the last good checkpoint, repair only what broke.",
        ["lgm doctor", "lgm demo", "lgm serve --port 8765"],
    ),
    "lgm doctor": (
        "check Python, flyctl, Fly login, connectors (read-only, via the live desk) and the state folder",
        ["lgm doctor", "LGM_DESK_URL=http://127.0.0.1:8765 lgm doctor"],
    ),
    "lgm platform": ("verify the real Sprite/Box gate", ["lgm platform verify"]),
    "lgm platform verify": (
        "check the Sprite/Box platform gate; --live creates and deletes three disposable Sprites",
        ["lgm platform verify", "lgm platform verify --live --env-file .env"],
    ),
    "lgm platform cleanup": (
        "delete what a gate receipt created",
        ["lgm platform cleanup .lgm/platform/receipt.json"],
    ),
    "lgm demo": (
        "run the clearly labeled local sample night end to end",
        ["lgm demo", "lgm demo --no-venvs --record-only"],
    ),
    "lgm serve": (
        "open the incident desk in your browser",
        ["lgm serve", "lgm serve --host 0.0.0.0 --port 8080"],
    ),
    "lgm runs": ("list runs and features in this state folder", ["lgm runs"]),
    "lgm show": ("print one run as JSON", ["lgm show run-045f5124f4b9"]),
    "lgm investigate": (
        "bisect checkpoints in disposable labs to find the culprit action",
        ["lgm investigate run-045f5124f4b9"],
    ),
    "lgm rewind": (
        "preview a full rewind in a lab (nothing is written to the machine)",
        ["lgm rewind run-045f5124f4b9"],
    ),
    "lgm propose": (
        "propose and lab-verify a selective repair",
        [
            "lgm propose run-045f5124f4b9",
            "lgm propose run-045f5124f4b9 --proposal repair.json",
        ],
    ),
    "lgm apply": (
        "apply a verified repair (operator fallback: journaled as operator-cli, never WorkOS)",
        ["lgm apply run-045f5124f4b9 proposal-140602de321a"],
    ),
    "lgm decline": (
        "close a held or incomplete run without repairing it (frees a kept bench; journaled as operator-cli)",
        ['lgm decline run-045f5124f4b9 --reason "owner: decline, not needed"'],
    ),
    "lgm retest": (
        "re-verify a proposal against the machine as it is now",
        ["lgm retest run-045f5124f4b9"],
    ),
    "lgm night-two": (
        "run the next session and check the guard blocks the same damage",
        ["lgm night-two run-045f5124f4b9"],
    ),
    "lgm publish": (
        "retry writing the incident to memory (Box, Pinecone)",
        ["lgm publish run-045f5124f4b9"],
    ),
    "lgm seed": (
        "create a sample run without recovering it",
        ["lgm seed", "lgm seed --night sample"],
    ),
    "lgm agent": (
        "run the coding agent on a run's machine",
        [
            'lgm agent run-045f5124f4b9 --task "Make proj-a start on boot"',
            "lgm agent run-045f5124f4b9 --task-from-box",
        ],
    ),
    "lgm export": (
        "write a run's private raw evidence to a file (review before sharing)",
        ["lgm export run-045f5124f4b9 --output run.json"],
    ),
    "lgm init-run": (
        "register controller-owned checks and initial files (cloud mode)",
        ["lgm init-run project.json"],
    ),
    "lgm act": (
        "explicit human tool action / scoped override",
        [
            "lgm act run-045f5124f4b9 action.json",
            'lgm act run-045f5124f4b9 action.json --override-reason "owner asked"',
        ],
    ),
    "lgm guard": (
        "the incident-memory guard",
        ['lgm guard check "crontab -r"', "lgm guard refresh"],
    ),
    "lgm guard check": (
        "would the guard block this command?",
        ['lgm guard check "crontab -r"'],
    ),
    "lgm guard refresh": ("rebuild the guard from memory", ["lgm guard refresh"]),
    "lgm guard disable": (
        "stop one incident from blocking (then refresh)",
        ["lgm guard disable incident-3f9a"],
    ),
    "lgm tonight": (
        "Box tonight/ inbox: the owner's task.txt and the morning answer",
        ["lgm tonight check", "lgm tonight answer run-045f5124f4b9"],
    ),
    "lgm tonight check": (
        "print tonight's unseen task, or null",
        ["lgm tonight check", "lgm tonight check --claim"],
    ),
    "lgm tonight write-task": (
        "operator: write tonight/task.txt through the Box connector, at the owner's request "
        "(the night labels it the operator's task, never the owner's)",
        [
            'lgm tonight write-task "Make the dev server in ~/proj-a restart automatically every night at 03:00."'
        ],
    ),
    "lgm tonight answer": (
        "write tonight/<date> answer.md (+ briefing.mp3)",
        ["lgm tonight answer run-045f5124f4b9 --date 2027-01-01"],
    ),
    "lgm search": ("search past incidents", ['lgm search "port 8080 in use"']),
    "lgm benchmark": (
        "score retrieval on a cases file",
        ["lgm benchmark examples/retrieval-cases-v2.json"],
    ),
    "lgm ask": (
        "ask a question about a run (local, free)",
        ['lgm ask run-045f5124f4b9 "what broke?"'],
    ),
    "lgm index": (
        "index one incident in Pinecone",
        ["lgm index incident-3f9a"],
    ),
    "lgm reuse": (
        "verify a prior repair against current evidence",
        ["lgm reuse run-045f5124f4b9 incident-3f9a"],
    ),
    "lgm jobs": (
        "inspect / explicitly abandon interrupted server jobs",
        ["lgm jobs", "lgm jobs --abandon job-6fab0ae581c3"],
    ),
    "lgm locks": (
        "inspect / release workbench leases",
        ["lgm locks", "lgm locks --release workbench --owner lease-1234"],
    ),
    "lgm cloud": ("Sprites resources owned by LGM", ["lgm cloud resources"]),
    "lgm cloud create-controller": (
        "create the persistent controller Sprite (after the platform gate passes)",
        ["lgm cloud create-controller"],
    ),
    "lgm cloud resources": ("list Sprites this state created", ["lgm cloud resources"]),
    "lgm cloud delete": (
        "delete one owned Sprite",
        ["lgm cloud delete lgm-lab-f230c03314fb"],
    ),
    "lgm cloud sweep-labs": (
        "list leaked lgm-lab-* Sprites; --delete removes them",
        ["lgm cloud sweep-labs", "lgm cloud sweep-labs --older-than 30 --delete"],
    ),
    "lgm cloud pat-down": (
        "count key-shaped strings on each LGM Sprite; caches counts for the site",
        ["lgm cloud pat-down", "lgm cloud pat-down --sprite lgm --sprite lab"],
    ),
    "lgm cloud bench-init": (
        "on the controller: lock down the kept bench Sprite and take its base checkpoint",
        ["lgm cloud bench-init --env-file /home/sprite/lgm-night.env"],
    ),
    "lgm cloud bench-status": (
        "on the controller: is the kept bench free, running a night, or held by an open run?",
        ["lgm cloud bench-status --env-file /home/sprite/lgm-night.env"],
    ),
    "lgm cloud automation": (
        "Sprites automations on the controller: the scheduled night and the owner's Box nights",
        [
            "lgm cloud automation status",
            "lgm cloud automation install --dry-run",
            "lgm cloud automation install --name owner-nights",
            "lgm cloud automation disable --name owner-nights",
        ],
    ),
    "lgm night": (
        "one full night, end to end, no prompts",
        [
            "lgm night --unattended",
            "lgm night --unattended --night shared-config-parser",
            "lgm night --unattended --scripted --night shared-config-parser",
            "lgm night --unattended --task-from-box --spend owner-nights-spend.json",
        ],
    ),
}


def document(parser):
    """Give every parser (nested too) its description and an Examples epilog."""
    about, examples = HELP[parser.prog]
    parser.description = about
    parser.epilog = "Examples:\n" + "\n".join("  " + e for e in examples)
    parser.formatter_class = argparse.RawDescriptionHelpFormatter
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            # argparse lists only subcommands given help=; list all of them, in order.
            given = {c.dest: c.help for c in action._choices_actions}
            action._choices_actions = [
                action._ChoicesPseudoAction(
                    name, (), given.get(name) or HELP[sub.prog][0]
                )
                for name, sub in action.choices.items()
            ]
            for sub in action.choices.values():
                document(sub)
    return parser
