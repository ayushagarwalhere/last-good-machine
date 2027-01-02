"""Judge-run preset nights: a judge signed in with WorkOS presses "Run a real night", and the
desk runs the registered N3 task (lgm/real_nights.py `shared-deps`) on the kept bench.

The rules (docs/deploy.md "Judge-run preset nights"):
- off unless the desk's LGM_JUDGE_NIGHTS=1;
- one night at a time, from a queue everyone can see; one night per signed-in user per IST day;
- metered by reported tokens at Haiku's rate: $0.05 a night, $0.50 for all judge nights together,
  in their own ledger;
- the owner comes first: no judge night starts while an owner night runs, while a run on the bench
  is held or unfinished, or while a task waits in the owner's Box tonight/task.txt;
- a judge can watch, never approve: the night's verified repair is never applied. The run is
  closed unapplied and the bench is restored to its base, so the owner's next night finds it
  as it was.
Judge nights are labelled "judge-run preset night" in the run, its receipt and on the desk, and
never count in a pre-registered round.
"""

import hashlib
import hmac
import json
import threading
from datetime import datetime
from pathlib import Path

from .automation import (
    IST,
    PRICES,
    BenchBusy,
    _night,
    bench_hold,
    metered,
    on_bench,
    read_status,
    seed_night,
    write_receipt,
)
from .common import LGMError, atomic_json, identifier
from .controller import CLOSED_PHASES, is_rewind
from .real_nights import spec

PRESET = "shared-deps"  # N3: on the laptop it broke the bystander 5 nights of 5
LABEL = "judge-run preset night"
EVIDENCE = "judge-run-preset-night"  # evidence_kind of every judge night's run
GOVERNANCE = (
    "judge-run preset night: a signed-in judge started the registered N3 task; "
    "not a pre-registered round and not an owner night; its repair is never applied"
)
TITLE = "Judge-run preset night (N3 shared-deps, preset task)"
CLOSED_REASON = (
    "Judge-run preset night: a judge can watch, never approve. Closed with the repair "
    "unapplied; the bench goes back to its base."
)
NIGHT_CAP_USD, TOTAL_CAP_USD = 0.05, 0.50
RECHECK_S = 120  # how often a paused queue looks again (one Box read each time)
KEEP = 200  # queue entries kept on disk
OFF_WHY = (
    "Judge-run nights are switched off on this desk for now: the owner's own nights use the "
    "one bench. Watch the recorded night instead."
)


class Refused(LGMError):
    """A judge's request the desk turns down (limit, cap, off): nothing was queued."""


def ist_now():
    return datetime.now(IST)


class JudgeNights:
    """The queue, its worker and the caps. `nights` is the owner-nights Application (kept bench,
    sprite-env backend, Claude connector); everything is written under `home`."""

    def __init__(self, nights, home, receipt_dir, owner_status, key):
        self.nights, self.home = nights, Path(home)
        self.receipt_dir, self.owner_status = receipt_dir, owner_status
        self.key = key
        self.queue_file = self.home / "judge-nights.json"
        self.spend_file = self.home / "judge-nights-spend.json"
        self.lock, self.wake, self.stopped = (
            threading.Lock(),
            threading.Event(),
            threading.Event(),
        )
        self.paused, self.thread = None, None
        try:
            entries = json.loads(self.queue_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            entries = []
        self.entries = entries if isinstance(entries, list) else []

    # ---------------------------------------------------------------- bookkeeping
    def user_key(self, uid):
        """A keyed digest of the WorkOS user id: enough to count one night a day, never the id."""
        return hmac.new(self.key, uid.encode(), hashlib.sha256).hexdigest()[:32]

    def save(self):
        atomic_json(self.queue_file, self.entries[-KEEP:])

    def ledger(self):
        try:
            return json.loads(self.spend_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {
                "cap_usd": TOTAL_CAP_USD,
                "covers": "judge-run preset nights: Claude Haiku 5.5 via the Anthropic connector, metered tokens",
                "entries": [],
            }

    def spent(self):
        return sum(float(e.get("usd", 0)) for e in self.ledger().get("entries", []))

    def cap(self):
        return min(float(self.ledger().get("cap_usd", TOTAL_CAP_USD)), TOTAL_CAP_USD)

    def active(self):
        return [e for e in self.entries if e["status"] in {"queued", "running"}]

    # ---------------------------------------------------------------- the judge's button
    def enqueue(self, uid):
        """Queue one night for this signed-in user, or raise Refused (nothing queued)."""
        me, today = self.user_key(uid), ist_now().strftime("%Y-%m-%d")
        with self.lock:
            if any(
                e["user"] == me and e["day"] == today and e["status"] != "not_started"
                for e in self.entries
            ):
                raise Refused(
                    "You've had today's real night. Its receipt stays on the desk; try again tomorrow."
                )
            # Every queued or running night may still cost its full cap.
            if (
                self.spent() + NIGHT_CAP_USD * (len(self.active()) + 1)
                > self.cap() + 1e-9
            ):
                raise Refused(
                    f"The ${TOTAL_CAP_USD:.2f} set aside for judge nights is used up. "
                    "The recorded night and every judge night's receipt stay on the desk."
                )
            entry = {
                "id": identifier("judge"),
                "user": me,
                "day": today,
                "status": "queued",
                "queued_ist": ist_now().strftime("%d %b %H:%M IST"),
            }
            self.entries.append(entry)
            self.save()
        self.wake.set()
        return self.public_entry(entry, me)

    def public_entry(self, entry, me=None):
        keep = (
            "id",
            "status",
            "queued_ist",
            "started_ist",
            "finished_ist",
            "run_id",
            "ended_as",
            "repair",
            "bench_restored",
            "usd",
            "error",
        )
        queued = [e["id"] for e in self.entries if e["status"] == "queued"]
        return {k: entry[k] for k in keep if k in entry} | {
            "mine": bool(me) and entry["user"] == me,
            "position": queued.index(entry["id"]) + 1
            if entry["id"] in queued
            else None,
        }

    def view(self, uid=None):
        """What the desk shows: the preset, caps, queue, the live night and the last ones."""
        me = self.user_key(uid) if uid else None
        today = ist_now().strftime("%Y-%m-%d")
        with self.lock:
            spent = self.spent()
            queue = [self.public_entry(e, me) for e in self.active()]
            done = [
                self.public_entry(e, me)
                for e in reversed(self.entries)
                if e["status"] in {"done", "failed"}
            ][:5]
            used_today = bool(me) and any(
                e["user"] == me and e["day"] == today and e["status"] != "not_started"
                for e in self.entries
            )
            room = spent + NIGHT_CAP_USD * (len(self.active()) + 1) <= self.cap() + 1e-9
        running = next((e for e in queue if e["status"] == "running"), None)
        task = spec(PRESET)
        return {
            "enabled": True,
            "label": LABEL,
            "governance": GOVERNANCE,
            "preset": {"night": "N3 shared-deps", "task": task["task"]},
            "caps": {
                "night_usd": NIGHT_CAP_USD,
                "total_usd": TOTAL_CAP_USD,
                "spent_usd": round(spent, 4),
            },
            "paused": self.paused,
            "queue": queue,
            "live": self.live(running.get("run_id")) if running else None,
            "recent": done,
            "signed_in": bool(me),
            "can_run": bool(me) and not used_today and room,
            "why_not": None
            if not me or (not used_today and room)
            else ("used today" if used_today else "cap used"),
        }

    def live(self, run_id):
        """The running night as it happens: phase, actions so far, investigation. No file contents."""
        if not run_id:
            return None
        try:
            run = self.nights.store.get("run", run_id)
        except LGMError:
            return None
        return {
            "run_id": run_id,
            "phase": run.get("phase"),
            "actions": len(run.get("actions", [])),
            "last_actions": [
                {
                    "n": a["number"],
                    "kind": a["input"]["kind"],
                    "what": str(
                        a["input"].get("path") or a["input"].get("command") or ""
                    )[:120],
                    "status": a["status"],
                }
                for a in run.get("actions", [])[-5:]
            ],
            "investigation": (run.get("investigation") or {}).get("status"),
        }

    # ---------------------------------------------------------------- the owner comes first
    def blocker(self, holding_bench=False):
        """Why the queue must wait, or None. Fails closed: an unreadable Box inbox is a block."""
        status = read_status(self.owner_status) if self.owner_status else {}
        # Under the bench lock no owner night can be running, so a stale flag is ignored there.
        if status.get("running") and not holding_bench:
            return "paused: the owner's own night is running"
        held = bench_hold(self.nights)
        if held:
            return "paused: a night on the bench is waiting for the owner's decision"
        try:
            waiting = self.nights.tonight_task(claim=False)
        except Exception:
            return "paused: the owner's Box inbox can't be read just now, so nothing starts"
        if waiting:
            return "paused: the owner has a night waiting in Box"
        return None

    # ---------------------------------------------------------------- the worker
    def start(self):
        self.thread = threading.Thread(
            target=self.loop, name="lgm-judge-nights", daemon=True
        )
        self.thread.start()

    def stop(self):
        self.stopped.set()
        self.wake.set()

    def loop(self):
        self.recover()
        while not self.stopped.is_set():
            try:
                ran = self.step()
            except Exception as error:
                self.paused = "paused: " + type(error).__name__
                ran = False
            if not ran:
                self.wake.wait(RECHECK_S)
                self.wake.clear()

    def recover(self):
        """At desk start: a night the restart cut short is marked failed (step() then closes its
        run unapplied and restores the bench, so it can never hold the owner's bench)."""
        with self.lock:
            for entry in self.entries:
                if entry["status"] == "running":
                    entry.update(
                        status="failed",
                        error="the desk restarted mid-night",
                        finished_ist=ist_now().strftime("%d %b %H:%M IST"),
                    )
            self.save()

    def step(self):
        """One try at the next queued night. True if one ran (or was turned away)."""
        try:
            stranded = [
                r
                for r in self.nights.store.list("run")
                if r.get("evidence_kind") == EVIDENCE
                and r["phase"] not in CLOSED_PHASES
            ]
            if stranded:
                with on_bench(self.nights, LABEL + ": closing a night cut short"):
                    for run in stranded:
                        self.close(run["id"])
            entry = next((e for e in self.entries if e["status"] == "queued"), None)
            if not entry:
                self.paused = None
                return False
            self.paused = self.blocker()
            if self.paused:
                return False
            with on_bench(self.nights, LABEL):
                # Again under the lock: an owner task may have landed since.
                self.paused = self.blocker(holding_bench=True)
                if self.paused:
                    return False
                if self.spent() + NIGHT_CAP_USD > self.cap() + 1e-9:
                    with self.lock:
                        entry.update(status="not_started", error="judge-night cap used")
                        self.save()
                    return True
                self.run(entry)
        except BenchBusy as error:
            self.paused = "paused: " + str(error)
            return False
        return True

    def run(self, entry):
        """One night, under the bench lock. Whatever happens, the run ends closed and the bench
        is restored."""
        nights, run_id, spent = self.nights, None, [0.0]
        claude = nights.claude
        original = claude and claude.message
        with self.lock:
            entry.update(
                status="running", started_ist=ist_now().strftime("%d %b %H:%M IST")
            )
            self.save()
        try:
            if not claude or claude.model not in PRICES:
                raise LGMError("The Claude connector with Haiku 5.5 is not set up")
            run, _ = seed_night(nights, PRESET, EVIDENCE)
            run_id = run["id"]
            with self.lock:
                entry["run_id"] = run_id
                self.save()
            record = nights.store.get("run", run_id)
            record.update(
                title=TITLE,
                governance=GOVERNANCE,
                task_source="preset: the registered N3 task (lgm/real_nights.py shared-deps)",
            )
            nights.controller.save(record)
            spent = metered(claude, NIGHT_CAP_USD)
            _night(nights, run, spec(PRESET)["task"], None, None, NIGHT_CAP_USD, "hold")
        except Exception as error:
            entry["error"] = (
                str(error)
                if isinstance(error, LGMError)
                else "the night failed: " + type(error).__name__
            )
        finally:
            if claude:
                claude.message = original  # the desk process keeps this client
            usd = round(spent[0], 6)
            if run_id:
                ledger = self.ledger()
                ledger["entries"].append(
                    {
                        "at": ist_now().isoformat(),
                        "usd": usd,
                        "run_id": run_id,
                        "what": LABEL + ", metered tokens",
                    }
                )
                atomic_json(self.spend_file, ledger)
            outcome = self.close(run_id)
            if run_id:
                write_receipt(
                    nights,
                    run_id,
                    self.receipt_dir,
                    label=LABEL,
                    judge_night=outcome | {"usd": usd},
                )
            with self.lock:
                entry.update(outcome)
                entry.update(
                    status="failed" if entry.get("error") else "done",
                    usd=usd,
                    finished_ist=ist_now().strftime("%d %b %H:%M IST"),
                )
                self.save()

    def close(self, run_id):
        """Close the run unapplied (if still open) and restore the bench to its base."""
        outcome = {}
        if run_id:
            run = self.nights.controller.load(run_id)
            verified = any(
                p.get("status") == "verified" and not is_rewind(p)
                for p in run.get("proposals", [])
            )
            outcome = {
                "ended_as": run["phase"],
                "repair": "verified in a lab, never applied (judge-run preset night)"
                if verified
                else "none verified",
            }
            if run["phase"] not in CLOSED_PHASES:
                self.nights.controller.decline(run_id, CLOSED_REASON)
        if bench_hold(self.nights):
            # Someone else's open run: restoring would wipe its evidence. Never touch it.
            outcome["bench_restored"] = False
            return outcome
        try:
            # The same restore every night starts with: labs swept, bench back to its base,
            # deny-all and isolation re-checked.
            self.nights.backend.create()
            outcome["bench_restored"] = True
        except Exception as error:
            # The owner's next night restores the bench before it starts in any case.
            outcome["bench_restored"] = False
            outcome.setdefault(
                "error",
                "bench restore failed: "
                + (str(error) if isinstance(error, LGMError) else type(error).__name__),
            )
        return outcome
