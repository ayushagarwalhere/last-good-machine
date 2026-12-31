"""Evidence-only incident answers; no tools, approvals, or mutations.

The question picks the route (deterministic regex over the text, precedence fixed in
examples/deepgram-human/PREREG.md); every sentence comes from the run journal and cites its ids.
"""

import re

from .common import LGMError
from .integrations import QUESTION, keyterms, term_hit

# Precedence: approval question > cause > checkpoint > checks > path > fallback.
ROUTES = (
    ("approval", re.compile(r"approv|authori[sz]|\btoken\b|sign off", re.I)),
    ("cause", re.compile(r"\b(why|break|broke|broken|cause[sd]?|went wrong)\b", re.I)),
    ("checkpoint", re.compile(r"checkpoint|restor|rewind|roll ?back|lifeline", re.I)),
    (
        "checks",
        re.compile(
            r"\b(pass(ed)?|fail(ed|ing)?|checks?|green|red|project [ab])\b", re.I
        ),
    ),
)
FALLBACK_HINT = "I can answer about files, checkpoints, checks or the repair."


def journal_paths(run):
    """Every file the journal names, longest first, so a full path wins over its file name."""
    paths = [t for t in keyterms(run) if re.search(r"[./]", t) and " " not in t]
    for proposal in run.get("proposals", []):
        for key in ("path", "copy_to"):
            if (proposal.get("proposal") or {}).get(key):
                paths.append(proposal["proposal"][key])
    paths += (
        (run.get("application") or {}).get("verification", {}).get("changed_files", [])
    )
    return sorted(dict.fromkeys(paths), key=len, reverse=True)


def asked_paths(run, question):
    found = []
    for path in journal_paths(run):
        name = path.rsplit("/", 1)[-1]
        if term_hit(path, question) or (term_hit(name, question) and "/" in path):
            if not any(path in f or f.endswith("/" + name) for f in found):
                found.append(path)
    return found


def routes(run, question):
    """Matching routes in precedence order; ["fallback"] when nothing matches."""
    hits = []
    for name, pattern in ROUTES:
        if name == "approval" and not QUESTION.match(question):
            continue  # imperatives are refused upstream, never routed
        if pattern.search(question):
            hits.append(name)
    if asked_paths(run, question):
        hits.append("path")
    return hits or ["fallback"]


def cause(run):
    transitions = (run.get("investigation") or {}).get("transitions", [])
    reproduced = [t for t in transitions if t["status"] == "reproduced"]
    if reproduced:
        action = next(
            a for a in run["actions"] if a["id"] == reproduced[0]["action_id"]
        )
        label = action["input"].get(
            "command", action["input"].get("path", action["input"]["kind"])
        )
        return (
            f"Replaying action {action['number']} ({label}) reproduced Project B's checked failure. This identifies a reproduced transition, not a unique root cause.",
            [action["id"], reproduced[0]["replay"]["check"]["id"]],
        )
    if run.get("investigation"):
        return (
            "Investigation status is "
            + run["investigation"]["status"]
            + "; a stable reproduced transition has not been established.",
            [],
        )
    return "The incident has not been investigated yet.", []


def checks(run):
    application = run.get("application") or {}
    if application.get("status") == "applied":
        found = application["verification"]["checks"]
        paths = ", ".join(application["verification"]["changed_files"])
        return (
            f"The applied repair changed only {paths}. Project A's acceptance check and Project B's protected check both passed repeatedly; the protected upgrade source stayed intact.",
            [application["id"], found["a"]["id"], found["b"]["id"]],
        )
    final = run.get("final_checks") or {}
    if final:
        return (
            f"At task completion, Project A {'passed' if final['a']['passed'] else 'failed'} and Project B {'passed' if final['b']['passed'] else 'failed'}. No successful repair application is recorded.",
            [final["a"]["id"], final["b"]["id"]],
        )
    return "No check results are recorded for this night yet.", []


def checkpoint(run):
    application = run.get("application") or {}
    applied = next(
        (
            p
            for p in run.get("proposals", [])
            if p["id"] == application.get("proposal_id")
        ),
        None,
    )
    if applied and application.get("status") == "applied":
        step = applied["proposal"]
        source = step.get("from_checkpoint") or step.get("checkpoint")
        return (
            f"The repair took {step.get('path', 'the files')} from {source}, the last checkpoint before the culprit action; it did not rewind the whole machine.",
            [x for x in (applied["id"], source, application["id"]) if x],
        )
    transitions = (run.get("investigation") or {}).get("transitions", [])
    if transitions:
        before = transitions[0]["before"]
        return (
            f"Nothing was restored. The last good checkpoint before the culprit action is {before}.",
            [before],
        )
    return "Nothing was restored, and no last good checkpoint has been found yet.", []


VERB = {"read_file": "read", "write_file": "wrote", "execute": "ran a command on"}


def path_answer(run, question):
    sentences, citations = [], []
    changed = (
        (run.get("application") or {}).get("verification", {}).get("changed_files", [])
    )
    for path in asked_paths(run, question)[:2]:
        touched = [
            a
            for a in run.get("actions", [])
            if path
            in (
                [a["input"].get("path")]
                + (a.get("write_set") or [])
                + a["input"].get("command", "").split()
            )
        ]
        if not touched:
            sentences.append(f"No recorded action touched {path}.")
        for action in touched[:3]:
            verb = VERB.get(action["input"].get("kind"), action["input"].get("kind"))
            blocked = (action.get("guard") or {}).get(
                "decision"
            ) == "block" or action.get("status") == "blocked"
            sentences.append(
                f"Action {action.get('number', '?')} {verb} {path}"
                + (", and the guard blocked it." if blocked else ".")
            )
            citations.append(action.get("id"))
        if path in changed:
            sentences.append(f"The applied repair changed {path}.")
            citations.append(run["application"]["id"])
    return " ".join(sentences), citations


def approval(run):
    pending = [
        p
        for p in run.get("proposals", [])
        if p.get("status") in {"verified", "proposed", "pending", "awaiting_approval"}
    ]
    application = run.get("application") or {}
    if application.get("status") == "applied":
        paths = ", ".join(application["verification"]["changed_files"])
        return (
            f"Nothing is waiting: the repair is already applied and changed only {paths}. Voice can ask, never approve.",
            [application["id"]],
        )
    if pending:
        step = pending[-1]["proposal"]
        files = (pending[-1].get("verification") or {}).get("changed_files") or [
            step.get("path")
        ]
        return (
            f"Typing the token would apply {step.get('op')}: {step.get('explanation', '')}. It would change only {', '.join(f for f in files if f)}. Voice can ask, never approve.",
            [pending[-1]["id"]],
        )
    return (
        "No repair is waiting for approval on this night. Voice can ask, never approve.",
        [],
    )


def fallback(run):
    (why, why_ids), (state, state_ids) = cause(run), checks(run)
    return f"{why} {state} {FALLBACK_HINT}", why_ids + state_ids


ANSWERS = {
    "fallback": fallback,
    "cause": cause,
    "checks": checks,
    "checkpoint": checkpoint,
    "approval": approval,
}


def answer(run, question):
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 2000:
        raise LGMError("Ask a short question about the selected incident")
    question = question.strip()
    found = routes(run, question)
    # A compound question gets its first two routes.
    parts = [
        path_answer(run, question) if name == "path" else ANSWERS[name](run)
        for name in found[:2]
    ]
    return {
        "question": question,
        "answer": " ".join(p[0] for p in parts if p[0]),
        "route": found[0],
        "routes": found,
        "citations": list(dict.fromkeys(c for p in parts for c in p[1] if c)),
        "source": "selected-incident-evidence",
        "can_approve_repair": False,
    }
