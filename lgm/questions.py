"""Evidence-only incident answers; no tools, approvals, or mutations."""

from .common import LGMError


def answer(run, question):
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 2000:
        raise LGMError("Ask a short question about the selected incident")
    citations = []
    sentences = []
    transitions = run.get("investigation", {}).get("transitions", [])
    reproduced = [t for t in transitions if t["status"] == "reproduced"]
    if reproduced:
        action = next(
            a for a in run["actions"] if a["id"] == reproduced[0]["action_id"]
        )
        label = action["input"].get(
            "command", action["input"].get("path", action["input"]["kind"])
        )
        sentences.append(
            f"Replaying action {action['number']} ({label}) reproduced Project B's checked failure. This identifies a reproduced transition, not a unique root cause."
        )
        citations.extend([action["id"], reproduced[0]["replay"]["check"]["id"]])
    elif run.get("investigation"):
        sentences.append(
            "Investigation status is "
            + run["investigation"]["status"]
            + "; a stable reproduced transition has not been established."
        )
    else:
        sentences.append("The incident has not been investigated yet.")
    application = run.get("application", {})
    if application.get("status") == "applied":
        checks = application["verification"]["checks"]
        paths = ", ".join(application["verification"]["changed_files"])
        sentences.append(
            f"The applied repair changed only {paths}. Project A's acceptance check and Project B's protected check both passed repeatedly; the protected upgrade source stayed intact."
        )
        citations.extend([application["id"], checks["a"]["id"], checks["b"]["id"]])
    else:
        checks = run.get("final_checks", {})
        if checks:
            sentences.append(
                f"At task completion, Project A {'passed' if checks['a']['passed'] else 'failed'} and Project B {'passed' if checks['b']['passed'] else 'failed'}. No successful repair application is recorded."
            )
            citations.extend([checks["a"]["id"], checks["b"]["id"]])
    return {
        "question": question.strip(),
        "answer": " ".join(sentences),
        "citations": list(dict.fromkeys(citations)),
        "source": "selected-incident-evidence",
        "can_approve_repair": False,
    }
