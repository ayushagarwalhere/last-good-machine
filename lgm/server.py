"""Small incident server. Private token API; serialized background work; no voice approvals.

A narrow public read-only API (/api/public/*) serves judges without a token: redacted
views, rate-limited reads, and a disposable local drill. It never touches the featured run.
"""

import base64
import functools
import gzip
import hashlib
import hmac
import html
import json
import re
import secrets
import shutil
import sys
import threading
import time
import urllib.parse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import judge_nights, knit, personal, public_views
from .automation import OWNER_EVIDENCE, decide_held, night_labels
from .common import LGMError, digest, identifier, now
from .integrations import (
    CONFIDENCE_GATE,
    CUSTOM_INTENTS,
    LISTEN_LANGUAGE,
    REFUSAL_LINE,
    approval_request,
    boundary_path,
    keyterms,
    map_terms,
    pkce_pair,
    refusal_layers,
    replace_pairs,
    spoken_keyterms,
    term_hit,
    unsure_terms,
)
from .questions import answer
from .store import Store

try:
    from .drill import run_drill
    from .fixture import DRILL_OPTIONS
except ImportError:  # the drill is optional; the public desk works without it
    run_drill, DRILL_OPTIONS = None, []

STATIC = Path(__file__).parent / "web"
# The Vite build names its bundles by content hash (assets/index-<hash>.js), so a browser may keep one
# for a year; every other file keeps its name across builds and is never cached.
IMMUTABLE = "public, max-age=31536000, immutable"


@functools.lru_cache(maxsize=1)
def graded_nights():
    """run id -> the graded nights index entry (lgm/web/nights.json, scripts/build_nights_index.py)."""
    try:
        data = json.loads((STATIC / "nights.json").read_text(encoding="utf-8"))
        return {
            n["run"]: n for n in data["nights"] if isinstance(n, dict) and n.get("run")
        }
    except (OSError, ValueError, KeyError, TypeError):
        return {}


@functools.lru_cache(maxsize=64)
def gzipped(path, mtime_ns, size):
    """One static text file, gzipped once per version (keyed by mtime and size), not on every request."""
    return gzip.compress(Path(path).read_bytes(), 6)


def accepts_gzip(header):
    """True when an Accept-Encoding header allows gzip (a q=0 entry refuses it)."""
    for part in (header or "").split(","):
        name, _, params = part.partition(";")
        if name.strip().lower() in ("gzip", "*"):
            q = params.strip().lower()
            try:
                return not q.startswith("q=") or float(q[2:]) > 0
            except ValueError:
                return False
    return False


# The real 403 recorded live on the guard file, shown until this desk makes its own.
BOX_REFUSAL_RECEIPT = (
    Path(__file__).resolve().parents[1] / "examples" / "box-refusal" / "refusal.json"
)
# The real Sprite night the public desk features (examples/featured-night/README.md):
# round 6 night 9, the owner-approved repair.
SEED_DIR = Path(__file__).resolve().parents[1] / "examples" / "featured-night"
FEATURED_RECEIPT = SEED_DIR / "round6" / "run-918f0c7731cb.json"
READ_ONLY_RECEIPT = (
    "The featured night is a recorded receipt from a real Sprite night; it is read-only"
)


def ticket(text):
    return hashlib.sha256(text.encode()).hexdigest()


# Read-only operations answer inline so they never wait behind a long queued job.
INLINE = {"ask", "guard", "search", "voice", "memory"}
MAX_AUDIO = 250 * 1024
HOUR, DAY = 3600, 86400
# (scope, limit, window seconds). "client" is the rightmost X-Forwarded-For entry (appended by
# the Sprite proxy, so a visitor can't spoof it), else the TCP peer.
LIMITS = {
    "ask": [("all", 1000, HOUR), ("client", 120, HOUR)],  # local and free
    "search": [("all", 120, HOUR), ("client", 30, HOUR)],
    "memory": [
        ("all", 120, HOUR),
        ("client", 20, HOUR),
    ],  # Pinecone + Box reads per ask
    "guard": [("all", 120, HOUR), ("client", 30, HOUR)],
    "voice": [("all", 100, DAY), ("client", 10, DAY)],
    "drill": [
        ("all", 6, HOUR),
        ("all", 40, DAY),
    ],  # peer IP is unreliable behind the Sprite proxy,
    "login": [("all", 120, HOUR), ("client", 20, HOUR)],
    "audit_portal": [("all", 60, HOUR), ("client", 5, HOUR)],
    "mcp": [("all", 3000, HOUR), ("client", 300, HOUR)],  # file reads only
}
MEMORY_QUERY_MAX = 300
LIMIT_MESSAGE = (
    "Public demo limit reached. The recorded night and its receipts stay available."
)
# Deepgram spend caps per day across all visitors (prerecorded STT seconds, TTS characters).
VOICE_SECONDS_PER_DAY, TTS_CHARS_PER_DAY = 15 * 60, 15000
MIN_AUDIO = 2048
VOICE_LIMIT_MESSAGE = (
    "Today's voice minutes are used up. Here's the recorded morning briefing instead."
)
DROP_KEYS = re.compile(
    r"token|secret|password|api_?key|connection|authorization|cookie|client_?ip|remote_addr|^raw|provider_body|^headers$|^_box_record_id$|^state_dir$|^user_id$",
    re.I,
)
HOST_PATH = re.compile(
    r"(?<![A-Za-z0-9])[A-Za-z]:[\\/][^\s\"']*|/(?:home|Users|root|tmp|var|etc|opt|srv|mnt|private)/[^\s\"']*"
)
PUBLIC_OPERATIONS = INLINE | {"drill"}
BOX_VIEW_SECONDS = 300
BOX_NOTE = (
    "Box links open only for the Box account owner; nothing in Box is shared publicly."
)
# Owner sign-in (WorkOS AuthKit, PKCE): a signed-in owner may approve or decline a repair and
# answer the morning note (keep/undo, whose file is this), nothing else.
OWNER_OPERATIONS = {"apply", "decline", "decide", "boundary", "retest"}
# With LGM_REPAIR_APPROVAL=workos these two need a WorkOS approver; the operator token alone is refused.
REPAIR_DECISIONS = {"apply", "decline"}
LOGIN_TTL, SESSION_TTL, MAX_PENDING_LOGINS = 600, 12 * HOUR, 200
STEP_UP_SECONDS = 300  # an approval needs a sign-in at most this old (WorkOS auth_time)
SESSION_COOKIE = "lgm_session"
# A judge's sign-in (any WorkOS account): may press "Run a real night", nothing else. Its own
# cookie and key, so it can never pass for the owner's session.
JUDGE_COOKIE = "lgm_judge"
JUDGE_SIGNED_IN = object()  # finish_login's message for a judge sign-in


class Limited(LGMError):
    def __init__(self, message, **extra):
        super().__init__(message)
        self.extra = {k: v for k, v in extra.items() if v}


class SignedOut(LGMError):
    def __init__(self, message, **extra):
        super().__init__(message)
        self.extra = extra


class Busy(LGMError):
    def __init__(self, message, **extra):
        super().__init__(message)
        self.extra = extra


SECRET_SETTING = re.compile(r"(TOKEN|KEY|SECRET|PASSWORD|CONNECTION_ID)$")


def redact(value, secret_values=()):
    """Public copy: no tokens, connection IDs, host paths, raw provider bodies or client IPs."""
    if isinstance(value, dict):
        return {
            k: redact(v, secret_values)
            for k, v in value.items()
            if not DROP_KEYS.search(str(k))
        }
    if isinstance(value, list):
        return [redact(v, secret_values) for v in value]
    if isinstance(value, str):
        for secret in secret_values:
            value = value.replace(secret, "[redacted]")
        return HOST_PATH.sub("[path]", value)
    return value


class Limiter:
    # shortcut: in-memory sliding windows, reset on restart and per process; move to the journal if the desk ever runs more than one process.
    def __init__(self):
        self.hits, self.lock = {}, threading.Lock()

    def allow(self, operation, client, at=None):
        at = time.monotonic() if at is None else at
        with self.lock:
            buckets = []
            for scope, limit, window in LIMITS[operation]:
                key = (operation, scope, window, client if scope == "client" else "")
                hits = self.hits.setdefault(key, deque())
                while hits and hits[0] <= at - window:
                    hits.popleft()
                if len(hits) >= limit:
                    return False
                buckets.append(hits)
            for hits in buckets:
                hits.append(at)
            return True

    def left(self, operation, at=None):
        at = time.monotonic() if at is None else at
        with self.lock:
            return min(
                limit
                - sum(
                    1
                    for t in self.hits.get((operation, scope, window, ""), ())
                    if t > at - window
                )
                for scope, limit, window in LIMITS[operation]
                if scope == "all"
            )


class IncidentServer(ThreadingHTTPServer):
    daemon_threads = True
    # The page opens ~20 files at once (bundles, fonts, art); the default backlog of 5 makes some
    # connections refused (Windows) or retried after a second (Linux) while the rest are served.
    request_queue_size = 128

    def handle_error(self, request, client_address):
        # A browser that leaves mid-download (a reload, a closed tab) is not a server fault:
        # no traceback for it. Anything else is still reported.
        if isinstance(sys.exc_info()[1], ConnectionError):
            return
        super().handle_error(request, client_address)

    def __init__(
        self,
        address,
        app,
        token=None,
        public_origin=None,
        public_hosts=(),
        featured_receipt=None,
        seed_dir=None,
        nights=None,
    ):
        local = address[0] in {"127.0.0.1", "localhost", "::1"}
        if not local and (
            not token
            or len(token) < 32
            or not public_origin
            or not public_origin.startswith("https://")
        ):
            raise LGMError(
                "A non-loopback server needs a 32+ character LGM_UI_TOKEN and HTTPS LGM_PUBLIC_ORIGIN"
            )
        self.app, self.local = app, local
        # The owner-nights store on this Sprite (lgm/automation.py owner_night): its held nights
        # are decided here through the same WorkOS step-up as the desk's own repairs.
        self.nights = nights
        self.replays = {}  # recorded drill replays, id "replay-<option>"
        self.token = token or secrets.token_urlsafe(32)
        self.public_origin = public_origin
        # Both public Sprite hosts (short URL and SERVICE--SPRITE--default--ORG) are allowed.
        self.public_hosts = {
            h.strip().lower()
            for h in [urllib.parse.urlsplit(public_origin or "").netloc, *public_hosts]
            if h and h.strip()
        }
        settings = getattr(app, "settings", {}) or {}
        self.secret_values = sorted(
            {self.token}
            | {
                str(v)
                for k, v in settings.items()
                if SECRET_SETTING.search(k) and len(str(v)) >= 6
            }
            | {
                str(a.root).replace("\\", "/") if slash else str(a.root)
                for a in (app, nights)
                if a
                for slash in (False, True)
            },
            key=len,
            reverse=True,
        )
        self.featured_id = settings.get("LGM_FEATURED_RUN") or None
        # Receipts `lgm night --unattended` writes on the controller (lgm/automation.py).
        nights = settings.get("LGM_NIGHT_RECEIPTS")
        self.night_receipts = Path(nights) if nights else None
        # The owner-nights poller's status (lgm/automation.py owner_night), rewritten each poll.
        owner = settings.get("LGM_OWNER_NIGHTS_STATUS")
        self.owner_nights_file = Path(owner) if owner else None
        self.receipt = self.load_receipt(featured_receipt)
        self.receipt_path = Path(featured_receipt) if self.receipt else None
        # Committed, redacted receipts (examples/featured-night): counted in the ledger and
        # listed under "recorded" so a fresh desk is never empty. None = the desk's own runs only.
        self.seeded, self.recorded = [], None
        if seed_dir:
            seed = Path(seed_dir)
            self.recorded = self.load_json(seed / "recorded.json")
            for path in sorted((seed / "round6").glob("run-*.json")):
                run = self.load_receipt(path)
                if run:
                    self.seeded.append(run)
            for path in sorted((seed / "drill-replays").glob("*.json")):
                replay = self.load_json(path)
                if isinstance(replay, dict) and replay.get("id", "").startswith(
                    "replay-"
                ):
                    self.replays[replay["id"]] = replay
        self.drill_off = settings.get("LGM_DRILL_OFF") == "1"
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lgm")
        self.drill_executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="lgm-drill"
        )
        self.queue_lock = threading.Lock()
        self.limiter = Limiter()
        self.drills = {}
        # Box public view costs ~6 Sprite execs: refreshed in the background, never per request.
        self.box_view, self.box_view_at, self.box_refreshing = None, None, False
        self.box_view_file = app.root / "public-box-view.json"
        self.box_refusal_file = app.root / "box-refusal.json"
        self.health_file = app.root / "public-health.json"
        self.health_lock = threading.Lock()
        self.health = self.load_json(self.health_file) or {}
        # Survive Box gateway 500s and restarts: start from the last good view on disk.
        self.box_view = self.load_json(self.box_view_file)
        if self.box_view:
            self.box_view["stale"] = (
                True  # last good view from disk until the next successful read
            )
        self.voice_day, self.voice_seconds, self.tts_chars = None, 0.0, 0
        self.voice_lock = threading.Lock()
        # Audio tickets: TTS only for sha256 of lines LGM itself wrote, never visitor text.
        self.tickets = {ticket(REFUSAL_LINE)}
        self.headers_logged = False
        # PKCE state -> (verifier, expiry). Server-side only, so the verifier never reaches a browser.
        self.logins, self.login_lock = {}, threading.Lock()
        self.session_key = hashlib.sha256(
            b"lgm-session|" + self.token.encode()
        ).digest()
        self.owner_id = settings.get("LGM_OWNER_USER_ID") or None
        # WorkOS decides who may approve: the role is read live from the organization on every
        # sign-in and every approve/decline, so removing it in WorkOS takes effect on the next click.
        self.approver_role = settings.get("LGM_WORKOS_APPROVER_ROLE") or None
        # stepup: every repair needs its own fresh sign-in (max_age=0), bound to that repair's digest.
        self.step_up = settings.get("LGM_REPAIR_APPROVAL") == "stepup"
        self.workos_only = settings.get("LGM_REPAIR_APPROVAL") in {"workos", "stepup"}
        self.judge_key = hashlib.sha256(b"lgm-judge|" + self.token.encode()).digest()
        # Judge-run preset nights (lgm/judge_nights.py): off unless LGM_JUDGE_NIGHTS=1, and only
        # with the owner-nights store, its receipts and its status file to stand behind.
        self.judges = None
        if settings.get("LGM_JUDGE_NIGHTS") == "1":
            if self.nights and self.night_receipts and self.owner_nights_file:
                self.judges = judge_nights.JudgeNights(
                    self.nights,
                    self.owner_nights_file.parent,
                    self.night_receipts,
                    self.owner_nights_file,
                    self.judge_key,
                )
            else:
                print(
                    "Judge nights stay off: they need the owner-nights store, "
                    "LGM_NIGHT_RECEIPTS and LGM_OWNER_NIGHTS_STATUS",
                    flush=True,
                )
        self.recover()
        super().__init__(address, Handler)
        if self.judges:
            self.judges.start()

    @staticmethod
    def load_json(path):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    @classmethod
    def load_receipt(cls, path):
        """A committed real-night receipt, or None so the desk falls back to its own runs."""
        data = cls.load_json(Path(path)) if path else None
        run = data.get("run") if isinstance(data, dict) else None
        if not (
            isinstance(run, dict)
            and run.get("evidence_kind") == "real-sprite-night"
            and run.get("id")
            and run.get("actions")
        ):
            return None
        return dict(run, receipt=dict(data.get("source") or {}, read_only=True))

    def is_receipt(self, run_id):
        return bool(self.receipt and run_id and run_id == self.receipt["id"])

    def run_record(self, run_id):
        return (
            self.receipt
            if self.is_receipt(run_id)
            else self.app.store.get("run", run_id)
        )

    def mark(self, connector, ok, detail=None):
        """Remember each connector's last success/failure; /api/public/health reads only this."""
        with self.health_lock:
            entry = self.health.setdefault(connector, {})
            entry["ok"] = ok
            entry["last_success" if ok else "last_error"] = now()
            if detail:
                entry["detail"] = detail
            try:
                self.health_file.write_text(json.dumps(self.health), encoding="utf-8")
            except OSError:
                pass

    def health_summary(self):
        features = self.app.status()["features"]
        with self.health_lock:
            connectors = {k: dict(v) for k, v in self.health.items()}
        for name in ("box", "pinecone", "deepgram", "claude"):
            connectors.setdefault(
                name, {"ok": None, "detail": "not used since the desk started"}
            )
        return {
            "connectors": connectors,
            "features": features,
            "featured_run": bool(self.featured()),
            "drill_enabled": self.drill_enabled(),
            # Last recorded success per connector from committed receipts; "connectors" stays live.
            "recorded": (self.recorded or {}).get("connectors"),
            "generated_at": now(),
        }

    def voice_budget(self, seconds=0.0, chars=0, check_only=False):
        """Daily Deepgram meter. Returns False when the day's cap is reached."""
        with self.voice_lock:
            day = time.strftime("%Y-%m-%d")
            if day != self.voice_day:
                self.voice_day, self.voice_seconds, self.tts_chars = day, 0.0, 0
            if check_only:
                return (
                    self.voice_seconds < VOICE_SECONDS_PER_DAY
                    and self.tts_chars < TTS_CHARS_PER_DAY
                )
            self.voice_seconds += seconds
            self.tts_chars += chars
            return True

    def recover(self):
        # One server process owns this journal, so at start every queued/running job and lease is stale.
        for job in self.app.store.list("job"):
            if job["status"] in {"queued", "running"}:
                job.update(
                    status="incomplete",
                    error="The server restarted before this operation finished",
                    finished_at=now(),
                )
                self.app.store.put("job", job["id"], job)
        for lock in self.app.store.locks():
            self.app.store.release_lock(lock["name"], lock["owner"])

    def server_close(self):
        if self.judges:
            self.judges.stop()
        self.executor.shutdown(wait=True, cancel_futures=True)
        self.drill_executor.shutdown(wait=True, cancel_futures=True)
        super().server_close()

    def job(self, operation, data):
        if operation not in INLINE and self.is_receipt(data.get("run_id")):
            raise LGMError(READ_ONLY_RECEIPT)
        if operation in INLINE:
            job = {"id": identifier("job"), "operation": operation, "started_at": now()}
            self.finish(job, operation, data)
            return job
        with self.queue_lock:
            active = [
                j
                for j in self.app.store.list("job")
                if j["status"] in {"queued", "running"}
            ]
            if active:
                raise LGMError("Another operation is running; wait for its receipt")
            key = identifier("job")
            job = {
                "id": key,
                "operation": operation,
                "status": "queued",
                "started_at": now(),
            }
            self.app.store.put("job", key, job)

        def work():
            job["status"] = "running"
            self.app.store.put("job", key, job)
            self.finish(job, operation, data)

        self.executor.submit(work)
        return job

    def finish(self, job, operation, data):
        try:
            job["result"] = self.dispatch(operation, data)
            job["status"] = "complete"
        except Exception as error:
            job.update(
                status="failed",
                error=str(error)
                if isinstance(error, LGMError)
                else "Operation failed: " + type(error).__name__,
            )
        finally:
            job["finished_at"] = now()
            self.app.store.put("job", job["id"], job)

    def dispatch(self, operation, data):
        app, controller = self.app, self.app.controller
        run_id = data.get("run_id")
        if operation == "sample":
            return app.sample()
        if operation == "investigate":
            return controller.investigate(run_id)
        if operation == "rewind":
            target = data.get("target", "start")
            if target not in {"start", "last_good"}:
                raise LGMError("Rewind target must be start or last_good")
            return controller.preview_rewind(run_id, target)
        if operation == "propose":
            return (
                controller.verify_repair(run_id, data["proposal"])
                if data.get("proposal")
                else app.propose(run_id)
            )
        if operation == "retest":
            return controller.retest(run_id)
        if operation in REPAIR_DECISIONS:
            home = self.home(run_id)

            def decide():
                if operation == "apply":
                    return home.apply(
                        run_id, data["proposal_id"], data.get("approved_by")
                    )
                reason = data.get("reason")
                return home.decline(
                    run_id,
                    (reason.strip() if isinstance(reason, str) else "")
                    or "Declined by the owner",
                    data.get("approved_by"),
                )

            if home is app:
                return decide()
            # An owner night: on the kept bench, under its lock, receipt and tonight line after.
            return decide_held(
                home, run_id, decide, self.night_receipts, self.owner_nights_file
            )
        if operation == "audit_export":
            if not getattr(app, "workos", None):
                raise LGMError("Connect the WorkOS connector first")
            return app.workos.export()
        if operation == "refresh":
            return app.memory.refresh()
        if operation == "disable":
            app.memory.disable(data["incident_id"])
            self.box_view_at = (
                None  # the Box guard line changed; refresh the cached public view
            )
            return {"status": "disabled_at_authority", "refresh_required": True}
        if operation == "box_refusal":
            if not hasattr(app.authority, "refusal"):
                raise LGMError("Connect Box first")
            card = app.authority.refusal(data["incident_id"])
            # Kept for the desk's Box card: the last real refusal, with its time.
            self.box_refusal_file.write_text(json.dumps(card), encoding="utf-8")
            self.box_view_at = None
            return card
        if operation == "box_search":
            if not hasattr(app.authority, "search"):
                raise LGMError("Connect Box first")
            return app.authority.search(data.get("query"))
        if operation == "guard":
            # The receipt's run is not in this desk's store; check against the desk's own guards.
            return app.try_guard(
                data["command"], None if self.is_receipt(run_id) else run_id
            )
        if operation == "night_two":
            return app.night_two(run_id)
        if operation == "publish":
            result = controller.retry_memory(run_id)
            app.publish_box(run_id)
            return result
        if operation == "index":
            if not app.semantic:
                raise LGMError(
                    "Pinecone is not configured; keyword search is available"
                )
            return app.index_incident(data["incident_id"])
        if operation == "dismiss_review":
            return app.dismiss_review(data["incident_id"])
        if operation == "search":
            # Past nights from every workbench: the desk's own backend is a local replay, and
            # filtering on it would hide the real Sprite incidents. The guard keeps its filter.
            return app.retrieval.search(data["query"], None)
        if operation == "memory":
            return app.ask_memory(data["query"])
        if operation == "reuse":
            return app.reuse(run_id, data["incident_id"])
        if operation == "decide":
            return app.decide(run_id, data.get("choice"))
        if operation == "boundary":
            # Answer to the brief's ask-once question; typed or voice on the page goes through here too.
            saved = app.answer_boundary(data.get("path"), data.get("owner"))
            if data.get("request_id"):
                # Mine pressed after a spoken readback: tie the note to the Deepgram request.
                app.store.event(
                    "voice",
                    "voice_boundary_confirmed",
                    dict(saved, request_id=str(data["request_id"])[:100], at=now()),
                )
            return saved
        if operation == "ask":
            return answer(self.run_record(run_id), data["question"])
        if operation == "voice":
            if not app.speech:
                raise LGMError(
                    "Connect Deepgram on the controller first. Typed questions work now."
                )
            audio = base64.b64decode(data["audio"], validate=True)
            if not MIN_AUDIO <= len(audio) <= MAX_AUDIO:
                raise LGMError("Voice clips must be between 2 KB and 250 KB")
            run = self.run_record(run_id)
            terms, spoken_terms = keyterms(run), spoken_keyterms(run)
            full = getattr(app.speech, "transcribe_full", None)
            question, seconds, *heard = (
                full(
                    audio,
                    data["content_type"],
                    keyterms=spoken_terms,
                    intents=True,
                    replace=replace_pairs(run),
                    custom_intents=CUSTOM_INTENTS,
                    language=LISTEN_LANGUAGE,
                )
                if full
                else (app.speech.transcribe(audio, data["content_type"]), 0.0)
            )
            # Deepgram replace already wrote most spoken forms; our offline regex catches the rest.
            question = map_terms(question, terms)
            intents = list(heard[0]) if heard else []
            native = heard[1] if len(heard) > 1 and isinstance(heard[1], dict) else {}
            scored = native.get("intent_scores") or [(i, 0.0) for i in intents]
            low = [w for w, c in native.get("words", []) if c < CONFIDENCE_GATE]
            receipt_extra = {
                "heard_by": "Deepgram Nova-3",
                "request_id": native.get("request_id"),
                "keyterm_hits": [t for t in spoken_terms if term_hit(t, question)],
                "low_confidence_words": low,
            }
            self.voice_budget(seconds=seconds)
            layers = refusal_layers(question, scored)
            if layers["refused"] or approval_request(question, intents):
                # Voice can ask, never approve: refuse out loud and keep a receipt.
                receipt = dict(
                    {
                        "question": question[:300],
                        "intents": intents,
                        "refused": True,
                        "layer": "custom_intent"
                        if layers["custom_intent"]
                        else "regex",
                        "custom_intent": layers["custom_intent"],
                        "at": now(),
                    },
                    **receipt_extra,
                )
                app.store.event("voice", "voice_refusal", receipt)
                response = dict(
                    receipt,
                    answer=REFUSAL_LINE,
                    intent=intents[0] if intents else None,
                    executed=False,
                )
                response.update(self.spoken(REFUSAL_LINE, "alarm"))
                return response
            if data.get("boundary") is True:
                # A spoken boundary note is only read back; the owner's button writes it.
                path = boundary_path(question, run)
                unsure = unsure_terms(native.get("words", []), question, spoken_terms)
                needs_confirm = bool(unsure) or path is None
                app.store.event(
                    "voice",
                    "voice_boundary",
                    {
                        "transcript": question[:300],
                        "request_id": native.get("request_id"),
                        "words": native.get("words", []),
                        "boundary_path": path,
                        "needs_confirm": needs_confirm,
                        "at": now(),
                    },
                )
                return dict(
                    receipt_extra,
                    question=question,
                    boundary_path=path,
                    needs_confirm=needs_confirm,
                    answer=(
                        f"Did you mean {path}? Press Mine to keep the agent off it."
                        if path
                        else "I heard no file from last night's journal. Say the file name again."
                    ),
                )
            response = dict(answer(run, question), intents=intents, **receipt_extra)
            if data.get("speak") is True:
                self.tickets.add(ticket(response["answer"]))
                response.update(self.spoken(response["answer"]))
            return response
        raise LGMError("Unknown operation")

    def spoken(self, text, voice="narrator"):
        """Ticket-gated Flux TTS in parallel breaths, cached by voice + text hash."""
        if ticket(text) not in self.tickets:
            raise LGMError("Audio is only made for lines LGM already wrote")
        cache = self.app.root / "tts-cache"
        path = cache / (ticket(voice + "\n" + text)[:32] + ".mp3")
        timing = {"cached": True}
        if not path.is_file():
            if not self.voice_budget(check_only=True):
                return {"audio_note": VOICE_LIMIT_MESSAGE}
            spoken = self.app.speech.breath(text, voice)
            self.voice_budget(chars=len(text))
            cache.mkdir(parents=True, exist_ok=True)
            path.write_bytes(spoken["audio"])
            timing = {k: spoken.get(k) for k in ("first_audio_ms", "total_ms", "voice")}
            timing["breaths"] = len(spoken.get("chunks") or [])
            self.app.store.event("voice", "voice_tts", dict(timing, at=now()))
        return dict(
            timing,
            audio=base64.b64encode(path.read_bytes()).decode(),
            audio_type="audio/mpeg",
        )

    # Public read-only desk: no token, redacted, rate-limited, never the operator queue.
    def public(self, value):
        return redact(value, self.secret_values)

    def featured(self):
        if self.receipt:
            return self.receipt
        if self.featured_id:
            return self.app.store.get("run", self.featured_id)
        runs = [r for r in self.app.store.list("run") if "drill" not in r]
        return max(runs, key=lambda r: r.get("created_at", ""), default=None)

    def refusal_card(self):
        """This desk's last Box refusal, else the committed live one (it says when it was recorded)."""
        card = self.load_json(self.box_refusal_file) or self.load_json(
            BOX_REFUSAL_RECEIPT
        )
        return self.public(card) if isinstance(card, dict) else None

    def box_summary(self, run):
        if run is not None and run is self.receipt:
            # Only the Box folder this night itself wrote, never the desk's cached view of another incident.
            box = (run.get("night") or {}).get("box")
            return (
                dict(box, note=BOX_NOTE, recorded=True, refusal=self.refusal_card())
                if box
                else None
            )
        incident = (run or {}).get("incident") or {}
        if not incident.get("id") or not hasattr(self.app.authority, "public_view"):
            return None
        # None, not 0: monotonic() starts near 0 on a freshly booted machine
        stale = (
            self.box_view_at is None
            or time.monotonic() - self.box_view_at > BOX_VIEW_SECONDS
        )
        if stale and not self.box_refreshing:
            self.box_refreshing = True

            def work():
                try:
                    view = self.app.authority.public_view(incident["id"])
                    self.box_view = dict(
                        self.public(view),
                        note=BOX_NOTE,
                        refreshed_at=now(),
                        refusal=self.refusal_card(),
                    )
                    self.box_view_file.write_text(
                        json.dumps(self.box_view), encoding="utf-8"
                    )
                    self.mark("box", True)
                except Exception as error:
                    # keep the last good view, marked stale; try again after the next window
                    if self.box_view:
                        self.box_view = dict(self.box_view, stale=True)
                    self.mark("box", False, type(error).__name__)
                finally:
                    self.box_view_at, self.box_refreshing = time.monotonic(), False

            threading.Thread(target=work, daemon=True, name="lgm-box-view").start()
        return self.box_view

    def briefing_file(self, run):
        incident = (run or {}).get("incident") or {}
        if run is not None and run is self.receipt:
            # The recorded morning briefing committed next to the receipt, if there is one.
            path = self.receipt_path.parent / f"briefing-{incident.get('id')}.mp3"
            return path if incident.get("id") and path.is_file() else None
        path = self.app.briefing_path(incident["id"]) if incident.get("id") else None
        return path if path and path.is_file() else None

    def drill_options(self):
        return [{"id": o["id"], "label": o["label"]} for o in DRILL_OPTIONS]

    def ledger(self):
        runs = self.app.store.list("run")
        for extra in [*self.seeded, *([self.receipt] if self.receipt else [])]:
            if all(r.get("id") != extra["id"] for r in runs):
                runs = [*runs, extra]
        return personal.ledger(runs)

    def brief(self, run):
        if run is not self.receipt:
            return self.app.brief(run)
        # A recorded receipt takes no answers: no keep/undo, no ask-once question.
        return dict(
            personal.brief(
                run, None, None
            ),  # the ledger line would count only this one night
            decision_options=[],
            read_only=READ_ONLY_RECEIPT,
        )

    def public_summary(self):
        run = self.featured()
        receipt = run is not None and run is self.receipt
        live = run is not None and run.get("backend") not in {None, "local-simulation"}
        features = self.app.status()["features"]
        busy = any(d["status"] in {"queued", "running"} for d in self.drills.values())
        return {
            "featured": self.public(run if receipt else self.app.view(run["id"]))
            if run
            else None,
            # sprite-receipt: a real Sprite night, replayed from its committed receipt.
            "evidence": "sprite-receipt"
            if receipt
            else "sprite-live"
            if live
            else "sample-replay",
            "box": self.box_summary(run),
            "briefing": "/api/public/briefing.mp3" if self.briefing_file(run) else None,
            # Read from the local count file, never a live WorkOS call per request.
            "workos": self.app.workos.summary()
            if getattr(self.app, "workos", None)
            else None,
            "sign_in": self.sign_in_ready(),
            # brief: {text, decision_options, asked_once: {path, question} | null}; ledger: see lgm/personal.py.
            "brief": self.public(self.brief(run)) if run else None,
            "ledger": self.ledger(),
            # Other people's public harm reports: base rates + the date-held-out eval (lgm/personal.py).
            "others_nights": personal.others_nights(),
            # Pinecone's record in one object: recall works, blocking does not (lgm/personal.py).
            "pinecone": personal.pinecone_record(),
            # The desk shows its Ask the memory card only when this server has POST /api/public/memory.
            "memory_ask": True,
            "features": {
                "box": getattr(self.app.authority, "kind", "").startswith("box"),
                **features,
            },
            "drill": {
                "enabled": self.drill_enabled(),
                "busy": busy,
                "options": self.drill_options(),
                "left_this_hour": max(0, self.limiter.left("drill")),
                # Recorded replays to show first: GET /api/public/drill/<id>.
                "replays": [
                    {k: r.get(k) for k in ("id", "option", "recorded")}
                    for r in self.replays.values()
                ],
            },
            # Committed rounds, connector receipts and WorkOS events, each "recorded <date>".
            "recorded": self.recorded,
            "tonight": self.owner_nights(),
            "judge_nights": self.judge_view(),
        }

    def judge_view(self, uid=None):
        """The "Run a real night" card: off with its reason, or the queue, caps and live night."""
        if not self.judges:
            return {
                "enabled": False,
                "label": judge_nights.LABEL,
                "why": judge_nights.OFF_WHY,
            }
        view = self.judges.view(uid)
        return self.public(view) | {"sign_in_url": "/auth/login?judge=1"}

    def owner_nights(self):
        """The owner's Box phone nights: bench free/busy/held, a waiting task, the last night.
        None without a status file. Never the Box user's name or the task text."""
        if not self.owner_nights_file or not self.owner_nights_file.is_file():
            return None
        try:
            data = json.loads(self.owner_nights_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        keep = (
            "checked_ist",
            "governance",
            "bench",
            "task_waiting",
            "blocked",
            "running",
        )
        held, last = data.get("held_run"), data.get("last_night")
        return self.public(
            {k: data.get(k) for k in keep}
            | {
                "held_run": {k: held.get(k) for k in ("id", "phase")}
                if isinstance(held, dict)
                else None,
                "last_night": {
                    k: last.get(k) for k in ("run_id", "phase", "finished_ist")
                }
                if isinstance(last, dict)
                else None,
            }
        )

    def night_feed(self, limit=10):
        """Unattended nights, newest first: phase, checks, proposals and every lab (its
        inherited policy, egress probe and audit, fork/ready/destroy times). No file contents."""
        if not self.night_receipts or not self.night_receipts.is_dir():
            return {"nights": []}
        files = sorted(
            self.night_receipts.glob("run-*.json"),
            key=lambda f: f.stat().st_mtime,
            reverse=True,
        )[:limit]
        keep = (
            "run_id",
            "title",
            "evidence_kind",
            "governance",
            "label",  # "judge-run preset night" on those nights
            "judge_night",  # how a judge night ended, its repair (never applied) and restore
            "driver",
            "phase",
            "created_at",
            "finished_at_ist",
            "final_checks",
            "proposals",
            "timings",
        )
        nights = []
        for path in files:
            try:
                receipt = json.loads(path.read_text(encoding="utf-8"))
                investigation = receipt.get("investigation") or {}
                night = {k: receipt.get(k) for k in keep}
                if receipt.get("evidence_kind") == OWNER_EVIDENCE:
                    # Receipts written before the run carried it still say who wrote the task.
                    night |= night_labels(receipt)
                nights.append(
                    night
                    | {
                        "investigation_status": investigation.get("status"),
                        "labs": investigation.get("labs") or [],
                    }
                )
            except (OSError, ValueError, AttributeError):
                continue  # a half-written or foreign file never breaks the feed
        return self.public({"nights": nights})

    def sweater(self, run_id):
        """The knit pattern (lgm/knit.py) of one public night, or None. Public nights: the featured
        night, the committed round 6 receipts, this desk's unattended night receipts and the committed
        real-night receipts. Recorded nights say "recorded <date>"; the scripted sample says so."""
        if not re.fullmatch(r"run-[a-z0-9]{6,40}", run_id or ""):
            return None

        def day(stamp):
            try:
                return (
                    datetime.fromisoformat(str(stamp))
                    .astimezone(personal.IST)
                    .strftime("%d %b %Y")
                )
            except (TypeError, ValueError):
                return "date not recorded"

        def recorded(run):
            words = (run.get("receipt") or {}).get("recorded")
            return str(words) if words else "recorded " + day(run.get("created_at"))

        # Post-hoc work is labelled post hoc, as the graded nights index records it.
        graded = graded_nights().get(run_id) or {}
        flags = ["post hoc"] if graded and not graded.get("pre_registered") else []
        flags += ["repaired post hoc"] if graded.get("repaired_post_hoc") else []
        for run in [*([self.receipt] if self.receipt else []), *self.seeded]:
            if run["id"] == run_id:
                return knit.pattern(run, recorded(run), flags)
        featured = None if self.receipt else self.featured()
        if featured and featured.get("id") == run_id:
            sample = featured.get("backend") in {None, "local-simulation"}
            words = (
                "sample: not a real night"
                if sample
                else "live night " + day(featured.get("created_at"))
            )
            return knit.pattern(featured, words, flags)
        path = self.night_receipts / f"{run_id}.json" if self.night_receipts else None
        receipt = self.load_json(path) if path and path.is_file() else None
        if isinstance(receipt, dict) and receipt.get("run_id") == run_id:
            return knit.pattern(receipt, recorded(receipt), flags)
        key = public_views.night_keys().get(run_id)
        night = public_views.receipt(key) if key else None
        if isinstance(night, dict):
            flags = (["voided attempt"] if key.startswith("raw/void/") else []) + flags
            when = night.get("started_ist") or night.get("created_at")
            return knit.pattern(night, "recorded " + day(when), flags)
        return None

    def patdown(self):
        """The cached pat-down from `lgm cloud pat-down`; never runs a search per request."""
        path = self.app.root / "patdown.json"
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        keep = (
            "name",
            "checked",
            "files_scanned",
            "env_vars_scanned",
            "truncated",
            "patterns",
            "counts",
            "hits",
            "error",
        )
        return self.public(
            {
                "checked_at": data["checked_at"],
                "sprites": [{k: s[k] for k in keep if k in s} for s in data["sprites"]],
            }
        )

    def sign_in_ready(self):
        workos = getattr(self.app, "workos", None)
        return bool(workos and workos.client_id)

    def pending_approvals(self):
        """Repairs a visitor can press "Try to approve" on: each needs a fresh WorkOS sign-in."""
        found = []
        runs = self.app.store.list("run") + (
            self.nights.store.list("run") if self.nights else []
        )
        for run in runs:
            if run.get("phase") != "awaiting_approval":
                continue
            try:
                pending = self.pending_repair(run["id"])
            except LGMError:
                continue
            found.append(
                {
                    "run_id": run["id"],
                    "title": str(run.get("title") or "")[:120],
                    "owner_night": pending["owner_night"],
                    "proposal_sha256": pending["digest"][:16],
                    "approve_url": "/auth/login?approve=" + run["id"],
                    "decline_url": "/auth/login?decline=" + run["id"],
                }
            )
        return found[:10]

    def home(self, run_id):
        """The app whose store holds this run: the desk's own, else an owner-governed night in
        the nights' store (only those: other nights there are pre-registered rounds)."""
        try:
            self.app.store.get("run", run_id)
            return self.app
        except LGMError:
            if not self.nights:
                raise
        run = self.nights.store.get("run", run_id)
        if run.get("evidence_kind") != OWNER_EVIDENCE:
            raise LGMError("That night is not the desk's to decide.")
        return self.nights

    def audit_view(self):
        """Public approval trail: decision, actor type, role, time in IST. No names, emails or ids."""
        return self.public(
            {
                "sign_in": self.sign_in_ready(),
                "notice": "Signing in records your WorkOS user id and first name in this desk's "
                "audit log; this public view shows only actor type, role, decision and time.",
                "pending": self.pending_approvals() if self.sign_in_ready() else [],
                "trail": public_views.audit_trail(
                    self.app.store, *([self.nights.store] if self.nights else [])
                ),
            }
        )

    def pending_repair(self, run_id):
        """The repair an approve link is for: the newest verified, non-rewind proposal of a run
        waiting for approval, and the digest that binds a sign-in to exactly that proposal."""
        try:
            home = self.home(run_id) if isinstance(run_id, str) else None
            run = home and home.store.get("run", run_id)
        except LGMError:
            run = None
        if not run or run.get("phase") != "awaiting_approval":
            raise LGMError("No repair is waiting for approval on that run.")
        from .controller import is_rewind

        verified = [
            p
            for p in run.get("proposals", [])
            if p.get("status") == "verified" and not is_rewind(p)
        ]
        if not verified:
            raise LGMError("No verified repair is waiting on that run.")
        p = verified[-1]
        bound = {
            "run_id": run_id,
            "proposal_id": p["id"],
            "proposal": p["proposal"],
            "expected_state": p.get("expected_state"),
        }
        return {
            "run_id": run_id,
            "proposal_id": p["id"],
            "digest": digest(bound),
            "owner_night": home is not self.app,
        }

    def start_login(self, redirect_uri, approve=None, decline=None, judge=False):
        """A sign-in; with approve or decline, a fresh one bound to that run's repair digest;
        with judge, a judge's sign-in for "Run a real night" (any WorkOS account)."""
        run_id = approve or decline
        if judge and not self.judges:
            raise LGMError(judge_nights.OFF_WHY)
        pending = (
            dict(
                self.pending_repair(run_id), decision="apply" if approve else "decline"
            )
            if run_id
            else {"judge": True}
            if judge
            else None
        )
        verifier, challenge = pkce_pair()
        state, at = secrets.token_urlsafe(24), time.monotonic()
        with self.login_lock:
            for key in [k for k, v in self.logins.items() if v[1] <= at]:
                del self.logins[key]
            if len(self.logins) >= MAX_PENDING_LOGINS:
                raise Limited(
                    "Too many sign-ins in progress. Try again in a few minutes."
                )
            self.logins[state] = (verifier, at + LOGIN_TTL, pending)
        return self.app.workos.authorize_url(
            redirect_uri, state, challenge, fresh=bool(pending and not judge)
        )

    def step_up_approve(self, user, pending, role=None):
        """Apply (or decline) exactly the repair this fresh sign-in was started for, once.
        Returns the page text."""
        claims_ok = (
            user.get("sub") == user["id"]
            and user.get("iss")
            == "https://api.workos.com/user_management/"
            + str(self.app.workos.client_id)
            and isinstance(user.get("auth_time"), (int, float))
        )
        if (
            not claims_ok
        ):  # fail closed: no auth_time, no approval (never fall back to cookie age)
            self.refuse_step_up(
                user, pending, "the sign-in token had no usable auth_time"
            )
            raise LGMError(
                "WorkOS did not confirm when you signed in. Nothing was changed."
            )
        age = int(time.time() - user["auth_time"])
        if not 0 <= age <= STEP_UP_SECONDS:
            self.refuse_step_up(user, pending, f"sign-in was {age} s old")
            raise LGMError(
                f"That sign-in is {age} s old; approving needs one from the last {STEP_UP_SECONDS} s. Nothing was changed."
            )
        try:
            current = self.pending_repair(pending["run_id"])
        except LGMError:
            current = None
        if not current or current["digest"] != pending["digest"]:
            self.refuse_step_up(
                user, pending, "the repair changed after the sign-in started"
            )
            raise LGMError(
                "The repair changed after you started signing in. Nothing was changed; open it again."
            )
        decision = pending.get("decision", "apply")
        approved_by = {
            "user_id": user["id"],
            "name": user["first_name"][:60],
            "via": "workos",
            "step_up": True,
            "proposal_sha256": pending["digest"][:16],
            "auth_age_s": age,
            "auth_method": str(user.get("method") or "unknown")[:40],
            "session": hashlib.sha256(str(user.get("sid")).encode()).hexdigest()[:12],
            **({"role": role} if role else {}),  # the WorkOS role read live at sign-in
        }
        if decision == "decline":
            self.job(
                "decline",
                {
                    "run_id": pending["run_id"],
                    "reason": "Declined by the owner after a fresh WorkOS sign-in",
                    "approved_by": approved_by,
                },
            )
            return (
                f"Declined {age} s after a fresh WorkOS sign-in. Repair {pending['digest'][:12]} "
                "is not applied; the desk shows the result."
            )
        self.job(
            "apply",
            {
                "run_id": pending["run_id"],
                "proposal_id": pending["proposal_id"],
                "approved_by": approved_by,
            },
        )
        return (
            f"Approved {age} s after a fresh WorkOS sign-in. Repair {pending['digest'][:12]} "
            "is being applied now; the desk shows the result."
        )

    def refuse_step_up(self, user, pending, why, role=None):
        self.home(pending["run_id"]).store.event(
            pending["run_id"],
            "approval_refused",
            {
                "user_id": user["id"],
                "name": user["first_name"][:60],
                "role": role,
                "needs": "fresh sign-in bound to repair " + pending["digest"][:12],
                "operation": pending.get("decision", "apply") + ": " + why,
            },
        )

    def approver(self, uid):
        """(trusted, role). With an approver role set, WorkOS membership decides and the pinned
        owner id is not enough on its own. Raises if WorkOS cannot answer (fail closed)."""
        if self.approver_role:
            role = self.app.workos.member_role(uid)
            return role == self.approver_role, role
        return bool(self.owner_id and hmac.compare_digest(uid, self.owner_id)), None

    def refuse(self, user, role, operation, run_id):
        """Journal a refused approval; the WorkOS listener turns it into repair.approval_refused."""
        try:
            store = self.home(run_id).store if run_id else None
        except LGMError:
            return
        if not store:
            return
        store.event(
            run_id,
            "approval_refused",
            {
                "user_id": user["uid"],
                "name": user["name"],
                "role": role,
                "needs": self.approver_role,
                "operation": operation,
            },
        )

    def finish_login(self, state, code):
        """Returns (user, message). A cookie is issued only when user is the configured owner."""
        with self.login_lock:
            verifier, expires, pending = self.logins.pop(state or "", (None, 0, None))
        if not verifier or expires <= time.monotonic() or not code:
            raise LGMError(
                "This sign-in link expired or was already used. Start again."
            )
        user = self.app.workos.authenticate(code, verifier)
        if pending and pending.get("judge"):
            # Never the owner's session, whoever signs in: only the judge cookie follows.
            return user, JUDGE_SIGNED_IN
        if self.approver_role:
            trusted, role = self.approver(user["id"])
            if trusted:
                if pending:
                    return user, self.step_up_approve(user, pending, role)
                return user, None
            if pending:
                self.refuse_step_up(
                    user, pending, f"not {self.approver_role}", role or "not a member"
                )
            return (
                None,
                f"You signed in, but WorkOS does not list this account as {self.approver_role} "
                f"in this desk's organization (role: {role or 'not a member'}). Nothing was changed.",
            )
        if not self.owner_id:
            print(
                "WorkOS sign-in: set LGM_OWNER_USER_ID="
                + user["id"]
                + " to trust this account",
                flush=True,
            )
            return (
                None,
                f"Signed in, but this desk has no owner yet. Ask the operator to set LGM_OWNER_USER_ID={user['id']} and restart the desk.",
            )
        if not hmac.compare_digest(user["id"], self.owner_id):
            if pending:
                self.refuse_step_up(user, pending, "not the owner")
            return (
                None,
                "You signed in, but this account isn't the owner of this desk. Nothing was changed.",
            )
        if pending:
            return user, self.step_up_approve(user, pending)
        return user, None

    def session_cookie(self, user, at=None, key=None):
        payload = (
            base64.urlsafe_b64encode(
                json.dumps(
                    {
                        "uid": user["id"],
                        "name": user["first_name"][:60],
                        "exp": int((at or time.time()) + SESSION_TTL),
                    }
                ).encode()
            )
            .decode()
            .rstrip("=")
        )
        signature = hmac.new(
            key or self.session_key, payload.encode(), hashlib.sha256
        ).hexdigest()
        return payload + "." + signature

    @staticmethod
    def signed(cookie_header, cookie, key):
        """The payload of a signed cookie from a Cookie header: dict, False if forged, None if absent."""
        for part in (cookie_header or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name != cookie or "." not in value:
                continue
            payload, _, signature = value.rpartition(".")
            expected = hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(signature, expected):
                return False
            try:
                data = json.loads(
                    base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
                )
            except ValueError:
                return False
            return data if isinstance(data, dict) else False
        return None

    def judge_session(self, cookie_header, at=None):
        """A judge's session (uid, name) from the judge cookie, or None."""
        data = self.signed(cookie_header, JUDGE_COOKIE, self.judge_key)
        if (
            not data
            or not isinstance(data.get("uid"), str)
            or not isinstance(data.get("exp"), int)
            or data["exp"] <= (at or time.time())
        ):
            return None
        return data

    def session(self, cookie_header, at=None):
        """The owner's session from a Cookie header, or None. Owner is re-checked on every use."""
        data = self.signed(cookie_header, SESSION_COOKIE, self.session_key)
        if (
            not data
            # With a WorkOS role gate the role is re-read on every approval instead.
            or not (self.approver_role or self.owner_id)
            or (not self.approver_role and data.get("uid") != self.owner_id)
            or not isinstance(data.get("exp"), int)
            or data["exp"] <= (at or time.time())
        ):
            return None
        return data

    def queue_judge_night(self, judge):
        """POST /api/public/judge: queue one judge-run preset night for a signed-in judge."""
        if not self.judges:
            raise Busy(judge_nights.OFF_WHY)
        if not judge:
            raise SignedOut(
                "Sign in with WorkOS to run a real night. Signed out, you watch the recorded night.",
                sign_in_url="/auth/login?judge=1",
                sample=True,
            )
        try:
            entry = self.judges.enqueue(judge["uid"])
        except judge_nights.Refused as error:
            raise Limited(str(error)) from None
        return {
            "queued": self.public(entry),
            "judge_nights": self.judge_view(judge["uid"]),
        }

    def drill_enabled(self):
        return bool(run_drill and DRILL_OPTIONS and not self.drill_off)

    def public_operation(self, operation, data, client):
        if operation == "drill":
            return self.start_drill(data.get("option"), client)
        field = {
            "ask": "question",
            "search": "query",
            "guard": "command",
            "memory": "query",
        }.get(operation)
        longest = MEMORY_QUERY_MAX if operation == "memory" else 500
        if field and not (
            isinstance(data.get(field), str)
            and 1 <= len(data[field].strip()) <= longest
        ):
            raise LGMError(f"Send a {field} of at most {longest} characters")
        if operation == "voice" and not (
            isinstance(data.get("audio"), str)
            and isinstance(data.get("content_type"), str)
            and data["content_type"].startswith("audio/")
        ):
            raise LGMError("Send base64 audio and an audio/* content type")
        run = self.featured()
        if not run and operation not in {"search", "memory"}:
            raise LGMError("No recorded night is featured yet")
        if operation == "voice" and not self.voice_budget(check_only=True):
            raise Limited(
                VOICE_LIMIT_MESSAGE, fallback_audio="/api/public/briefing.mp3"
            )
        if not self.limiter.allow(operation, client):
            raise Limited(
                LIMIT_MESSAGE,
                fallback_audio="/api/public/briefing.mp3"
                if operation == "voice"
                else None,
            )
        safe = {
            k: data[k]
            for k in (
                "question",
                "query",
                "command",
                "audio",
                "content_type",
                "speak",
                "boundary",  # read back only; Mine (owner sign-in) writes the note
            )
            if k in data
        }
        connector = {
            "search": "pinecone",
            "memory": "pinecone",
            "voice": "deepgram",
        }.get(operation)
        try:
            result = self.dispatch(
                operation, dict(safe, run_id=run["id"] if run else None)
            )
        except Exception as error:
            if connector:
                self.mark(connector, False, type(error).__name__)
            raise
        if operation in {"search", "memory"} and self.app.semantic:
            self.mark("pinecone", result.get("mode") == "pinecone", result.get("note"))
        elif operation == "voice":
            self.mark("deepgram", True)
        if operation == "search":
            for hit in result.get("results", []):
                hit["authorizes_repair"] = False
        audio = result.pop(
            "audio", None
        )  # base64 speech must not pass the path scrubber
        result = self.public(result)
        if audio:
            result["audio"] = audio
        return result

    def start_drill(self, option, client):
        if not self.drill_enabled():
            raise LGMError(
                "The live drill is switched off. Watch the recorded night instead."
            )
        if option not in {o["id"] for o in DRILL_OPTIONS}:
            raise LGMError("Pick one of the listed drill options")
        with self.queue_lock:
            running = [
                k
                for k, d in self.drills.items()
                if d["status"] in {"queued", "running"}
            ]
            if running:
                raise Busy(
                    "Someone else is breaking it right now. Watch theirs.",
                    watch=running[0],
                )
            if not self.limiter.allow("drill", client):
                done = [d for d in self.drills.values() if d["status"] == "complete"]
                last = max(done, key=lambda d: d.get("finished_at", ""), default=None)
                raise Limited(
                    "You've used this hour's tries. Here's the last one.",
                    cached=last
                    and {
                        k: last[k]
                        for k in ("id", "status", "option", "result")
                        if k in last
                    },
                )
            key = identifier("drill")
            drill = {
                "id": key,
                "status": "queued",
                "option": option,
                "started_at": now(),
                "mode": "local-sample",
            }
            self.drills[key] = drill
            # shortcut: drill receipts live in memory (last 50), lost on restart; persist them if judges need history.
            for old in sorted(self.drills)[:-50]:
                if self.drills[old]["status"] not in {"queued", "running"}:
                    del self.drills[old]

        def work():
            drill["status"] = "running"
            root = self.app.root / "drills" / key
            try:
                run = run_drill(root, option)
                state = run.get("drill", {}).get("state_dir")
                stores = [Path(state)] if state else sorted(root.glob("drill-*"))
                if stores:
                    run = dict(
                        run, events=Store(stores[0] / "controller").events(run["id"])
                    )
                drill["result"], status = self.public(run), "complete"
            except Exception as error:
                status = "failed"
                drill["error"] = (
                    str(error) if isinstance(error, LGMError) else "The drill failed"
                )
            # Disposable copy: keep only the redacted receipt, never the files.
            shutil.rmtree(root, ignore_errors=True)
            drill["finished_at"] = now()
            drill["status"] = status

        self.drill_executor.submit(work)
        return {"id": key, "status": "queued"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # No request bodies, access tokens, incident questions, or signed URLs in logs.
        return

    def host_ok(self):
        host = self.headers.get("Host", "").lower()
        if self.server.local:
            return host in {
                f"127.0.0.1:{self.server.server_port}",
                f"localhost:{self.server.server_port}",
            }
        return host in self.server.public_hosts

    def client(self):
        if not self.server.headers_logged and not self.server.local:
            # Header NAMES only (never values), once, to confirm what the Sprite proxy adds.
            self.server.headers_logged = True
            print(
                "public request header names:", sorted(self.headers.keys()), flush=True
            )
        forwarded = self.headers.get("X-Forwarded-For", "")
        if forwarded and not self.server.local:
            return forwarded.split(",")[-1].strip() or self.client_address[0]
        return self.client_address[0]

    def same_origin(self):
        origin = self.headers.get("Origin")
        if not origin:
            return True
        if self.server.local:
            return origin == "http://" + self.headers.get("Host", "")
        return origin.lower() in {"https://" + h for h in self.server.public_hosts}

    def owner(self):
        return (
            self.server.session(self.headers.get("Cookie"))
            if self.same_origin()
            else None
        )

    def judge(self):
        return (
            self.server.judge_session(self.headers.get("Cookie"))
            if self.same_origin()
            else None
        )

    def redirect(self, location, cookies=None):
        """cookies: {name: value}; an empty value clears that cookie."""
        self.send_response(303 if cookies else 302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        for name, value in (cookies or {}).items():
            self.send_header(
                "Set-Cookie",
                f"{name}={value}; Path=/; Max-Age={SESSION_TTL if value else 0}; Secure; HttpOnly; SameSite=Lax",
            )
        self.end_headers()

    def sweater_file(self, run_id, name):
        """The night's sweater as SVG or PNG, or its 1200x630 share card (wear.png)."""
        night = self.server.sweater(run_id)
        if not night:
            return self.send(404, {"error": "No public night with that run id"})
        cache = "public, max-age=300"
        if name == "knit.png":
            return self.send(200, knit.png(night), "image/png", cache=cache)
        if name == "wear.png":
            return self.send(200, knit.card(night), "image/png", cache=cache)
        body = knit.svg(night).encode()
        if accepts_gzip(self.headers.get("Accept-Encoding")):
            return self.send(
                200, gzip.compress(body, 6), "image/svg+xml", "gzip", cache
            )
        return self.send(200, body, "image/svg+xml", cache=cache)

    def sweater_page(self, run_id):
        """The night's share URL: the chart, its downloads, and Open Graph tags for the share card."""
        night = self.server.sweater(run_id)
        if not night:
            return self.page(404, "No public night has that run id.", "Not found")
        run = html.escape(night["run_id"])
        host = self.headers.get("Host", "")  # host_ok() has already allowed it
        origin = self.server.public_origin or f"http://{host}"
        base = f"{origin}/api/public/nights/{run}"
        words = html.escape(knit.describe(night))
        title = f"The night's sweater: {run}"
        meta = "".join(
            f'<meta property="{k}" content="{v}">'
            for k, v in (
                ("og:type", "website"),
                ("og:title", title),
                ("og:description", words),
                ("og:url", f"{origin}/nights/{run}"),
                ("og:image", f"{base}/wear.png"),
                ("og:image:type", "image/png"),
                ("og:image:width", "1200"),
                ("og:image:height", "630"),
                ("og:image:alt", words),
            )
        )
        key = "".join(f"<li>{html.escape(line)}</li>" for line in knit.LEGEND)
        body = (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><meta name="description" content="{words}">{meta}'
            '<meta name="twitter:card" content="summary_large_image">'
            '<link rel="stylesheet" href="/plain.css"></head><body>'
            f'<main class="panel sweater"><h1>The night\'s sweater</h1><p>{words}</p>'
            f'<img src="/api/public/nights/{run}/knit.svg" alt="The knit chart of {run}">'
            '<p class="downloads">'
            f'<a href="/api/public/nights/{run}/knit.svg" download="{run}-sweater.svg">Download the chart (SVG)</a>'
            f'<a href="/api/public/nights/{run}/knit.png" download="{run}-sweater.png">Download the chart (PNG)</a>'
            f'<a href="/api/public/nights/{run}/wear.png" download="{run}-wear-it.png">Download the share card</a></p>'
            f"<h2>How to read it</h2><ul>{key}</ul>"
            '<p><a href="/">Back to the desk</a></p></main></body></html>'
        )
        return self.send(200, body.encode(), "text/html; charset=utf-8")

    def page(self, code, message, title="Owner sign-in"):
        body = (
            '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Last Good Machine</title>'
            '<link rel="stylesheet" href="/plain.css"></head><body><main class="panel"><h1>'
            + html.escape(title)
            + "</h1><p>"
            + html.escape(message)
            + '</p><p><a href="/">Back to the desk</a></p></main></body></html>'
        )
        return self.send(code, body.encode(), "text/html; charset=utf-8")

    def auth_get(self, path, query):
        if path == "/auth/me":
            user, judge = self.owner(), self.judge()
            return self.send(
                200,
                {
                    "sign_in": self.server.sign_in_ready(),
                    "signed_in": bool(user),
                    "name": user and user["name"],
                    "judge": bool(judge),
                },
            )
        if path == "/auth/logout":
            return self.redirect("/", {SESSION_COOKIE: "", JUDGE_COOKIE: ""})
        if not self.server.sign_in_ready():
            return self.page(404, "Owner sign-in is not configured on this desk.")
        if path == "/auth/login":
            if not self.server.limiter.allow("login", self.client()):
                return self.page(429, LIMIT_MESSAGE)
            origin = self.server.public_origin or "http://" + self.headers.get(
                "Host", ""
            )
            params = urllib.parse.parse_qs(query)
            approve = (params.get("approve") or [None])[0]
            decline = (params.get("decline") or [None])[0]
            judge = (params.get("judge") or [None])[0] == "1"
            try:
                if [bool(approve), bool(decline), judge].count(True) > 1:
                    raise LGMError(
                        "One sign-in does one thing: approve, decline or run a night. Nothing was changed."
                    )
                return self.redirect(
                    self.server.start_login(
                        origin.rstrip("/") + "/auth/callback", approve, decline, judge
                    )
                )
            except Limited as error:
                return self.page(429, str(error))
            except LGMError as error:
                return self.page(409, str(error))
        if path == "/auth/callback":
            params = urllib.parse.parse_qs(query)
            if params.get("error"):
                return self.page(400, "Sign-in was cancelled. Nothing was changed.")
            try:
                user, message = self.server.finish_login(
                    (params.get("state") or [""])[0], (params.get("code") or [""])[0]
                )
            except LGMError as error:
                return self.page(400, str(error))
            except Exception:
                return self.page(
                    502, "WorkOS could not confirm the sign-in. Try again in a minute."
                )
            if not user:
                return self.page(403, message)
            if message is JUDGE_SIGNED_IN:
                return self.redirect(
                    "/#real-night",
                    {
                        JUDGE_COOKIE: self.server.session_cookie(
                            user, key=self.server.judge_key
                        )
                    },
                )
            if message:  # a step-up approval: shown once, no long-lived cookie needed
                return self.page(200, message)
            return self.redirect(
                "/", {SESSION_COOKIE: self.server.session_cookie(user)}
            )
        return self.page(404, "Not found")

    def audit_portal(self):
        title = "WorkOS audit log"
        if not getattr(self.server.app, "workos", None):
            return self.page(
                404, "The WorkOS audit log is not set up on this desk.", title
            )
        if not self.server.limiter.allow("audit_portal", self.client()):
            return self.page(
                429, "Too many audit log links from here. Try again in an hour.", title
            )
        try:
            # Bearer URL, valid 5 minutes: minted per click, sent only as this 302, never stored.
            return self.redirect(self.server.app.workos.audit_portal_link())
        except Exception:
            return self.page(
                503, "The WorkOS audit viewer is unavailable right now.", title
            )

    def authorized(self):
        header = self.headers.get("Authorization", "")
        return self.same_origin() and hmac.compare_digest(
            header, "Bearer " + self.server.token
        )

    def send(
        self,
        code,
        body,
        content_type="application/json",
        encoding=None,
        cache="no-store",
    ):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        if encoding:
            self.send_header("Content-Encoding", encoding)
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self' blob: data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        if not self.head_only:
            self.wfile.write(body)

    def send_static(self, name, content_type):
        file = STATIC / name
        cache = IMMUTABLE if name.startswith("assets/") else "no-store"
        # Text compresses about 4x; fonts, images and video are already compressed.
        if content_type.startswith(("text/", "application/json")) and accepts_gzip(
            self.headers.get("Accept-Encoding")
        ):
            stat = file.stat()
            body = gzipped(str(file), stat.st_mtime_ns, stat.st_size)
            return self.send(200, body, content_type, "gzip", cache)
        return self.send(200, file.read_bytes(), content_type, cache=cache)

    head_only = (
        False  # set while answering HEAD: the same status and headers as GET, no body
    )

    def do_HEAD(self):
        self.head_only = True
        try:
            self.do_GET()
        finally:
            self.head_only = False

    def do_GET(self):
        if not self.host_ok():
            return self.send(403, {"error": "Unexpected host"})
        parts = urllib.parse.urlsplit(self.path)
        path = parts.path
        if path.startswith("/auth/"):
            return self.auth_get(path, parts.query)
        if path == "/audit/workos":
            return self.audit_portal()
        if path.startswith("/nights/"):
            return self.sweater_page(path.removeprefix("/nights/"))
        files = {"/": ("index.html", "text/html; charset=utf-8")}
        if path in files:
            file, mime = files[path]
            return self.send_static(file, mime)
        static = {
            ".json": "application/json",
            ".woff2": "font/woff2",
            ".txt": "text/plain; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".mp4": "video/mp4",
            ".webp": "image/webp",
            ".jpg": "image/jpeg",
        }
        name = path.lstrip("/")
        if (
            Path(name).suffix in static
            and re.fullmatch(
                r"(?:fonts/|assets/|art/|art/nights/)?[A-Za-z0-9][A-Za-z0-9._-]*", name
            )
            and (STATIC / name).is_file()
        ):
            # Fixed folders, no "..": the built bundles (assets/), the embroidery (art/), fonts, data files.
            return self.send_static(name, static[Path(name).suffix])
        if path == "/live-receipts.json":
            receipts = STATIC / "live-receipts.json"
            if receipts.is_file():
                return self.send(200, receipts.read_bytes(), "application/json")
            return self.send(404, {"error": "Not found"})
        if path == "/api/public":
            try:
                return self.send(200, self.server.public_summary())
            except LGMError as error:
                return self.send(404, {"error": str(error)})
        if path == "/api/public/audit":
            return self.send(200, self.server.audit_view())
        if path == "/mcp":
            return self.send(405, {"error": "POST JSON-RPC to /mcp"})
        if path == "/api/public/nights":
            return self.send(200, self.server.night_feed())
        if path == "/api/public/box":
            # The desk's Box card (docs/box-card.md): receipts only, redacted like every public view.
            return self.send(
                200,
                self.server.public(public_views.box_card(self.server.night_receipts)),
            )
        if path == "/api/public/judge":
            judge = self.judge()
            return self.send(200, self.server.judge_view(judge and judge["uid"]))
        if path == "/api/public/health":
            return self.send(200, self.server.public(self.server.health_summary()))
        if path == "/api/public/patdown":
            try:
                report = self.server.patdown()
            except (OSError, ValueError, KeyError, TypeError):
                return self.send(404, {"error": "The pat-down record is unreadable"})
            if not report:
                return self.send(
                    404, {"error": "Nobody has patted the Sprites down yet"}
                )
            return self.send(200, report)
        if path == "/api/public/briefing.mp3":
            briefing = self.server.briefing_file(self.server.featured())
            if not briefing:
                return self.send(404, {"error": "No morning briefing yet"})
            return self.send(200, briefing.read_bytes(), "audio/mpeg")
        if path.startswith("/api/public/drill/"):
            key = path.rsplit("/", 1)[-1]
            drill = self.server.drills.get(key) or self.server.replays.get(key)
            if not drill:
                return self.send(404, {"error": "Drill not found"})
            return self.send(
                200,
                {
                    k: drill[k]
                    for k in (
                        "id",
                        "status",
                        "option",
                        "result",
                        "error",
                        "recorded",
                        "mode",
                    )
                    if k in drill
                },
            )
        knitted = re.fullmatch(
            r"/api/public/nights/([^/]+)/(knit\.svg|knit\.png|wear\.png)", path
        )
        if knitted:
            return self.sweater_file(*knitted.groups())
        if path == "/api/session":
            return self.send(
                200,
                {"token": self.server.token}
                if self.server.local
                else {"token_required": True},
            )
        if path.startswith("/api/public/"):
            # The public side never asks for a token: a route this desk lacks is a 404, not a 401.
            return self.send(404, {"error": "Not found"})
        token_ok = self.authorized()
        if not token_ok and not (path.startswith("/api/jobs/") and self.owner()):
            return self.send(401, {"error": "API token required"})
        try:
            if path == "/api/state":
                return self.send(200, self.server.app.status())
            if path.startswith("/api/runs/"):
                run = self.server.app.view(path.rsplit("/", 1)[-1])
                return self.send(200, run)
            if path.startswith("/api/jobs/"):
                return self.send(
                    200, self.server.app.store.get("job", path.rsplit("/", 1)[-1])
                )
            return self.send(404, {"error": "Not found"})
        except LGMError as error:
            return self.send(404, {"error": str(error)})

    def body(self, limit):
        if not 0 < len(self.raw) <= limit:
            raise LGMError("Request body is empty or too large")
        request = json.loads(self.raw)
        if not isinstance(request, dict):
            raise LGMError("Send a JSON object")
        return request

    def public_post(self, operation):
        if not self.host_ok() or not self.same_origin():
            return self.send(403, {"error": "Same-origin request required"})
        if operation not in PUBLIC_OPERATIONS:
            return self.send(404, {"error": "Not found"})
        try:
            data = self.body(400000)
            result = self.server.public_operation(operation, data, self.client())
            return self.send(202 if operation == "drill" else 200, result)
        except Limited as error:
            return self.send(429, {"error": str(error), **error.extra})
        except Busy as error:
            return self.send(409, {"error": str(error), **error.extra})
        except (LGMError, ValueError) as error:
            return self.send(400, {"error": str(error)})
        except Exception:
            return self.send(
                500, {"error": "That didn't work. Please try again in a minute."}
            )

    def judge_post(self):
        if not self.host_ok() or not self.same_origin():
            return self.send(403, {"error": "Same-origin request required"})
        try:
            return self.send(202, self.server.queue_judge_night(self.judge()))
        except SignedOut as error:
            return self.send(401, {"error": str(error), **error.extra})
        except Limited as error:
            return self.send(429, {"error": str(error), **error.extra})
        except Busy as error:
            return self.send(409, {"error": str(error), **error.extra})

    def mcp_post(self):
        """Read-only MCP (JSON-RPC over HTTP): public receipts and health, never operator actions."""
        if not self.host_ok() or not self.same_origin():
            return self.send(403, {"error": "Same-origin request required"})
        if not self.server.limiter.allow("mcp", self.client()):
            return self.send(429, public_views.error(None, -32000, LIMIT_MESSAGE))
        try:
            request = json.loads(self.raw) if 0 < len(self.raw) <= 100000 else None
        except ValueError:
            return self.send(400, public_views.error(None, -32700, "Parse error"))
        result = public_views.mcp(self.server, request)
        if result is None:
            return self.send(202, b"", "application/json")
        return self.send(200, result)

    def do_POST(self):
        # Read the body before any refusal so the client is not reset mid-send.
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        self.raw = self.rfile.read(length) if 0 < length <= 1000000 else b""
        if not 0 <= length <= 1000000:
            self.close_connection = True
        path = urllib.parse.urlsplit(self.path).path
        if path == "/mcp":
            return self.mcp_post()
        if path == "/api/public/judge":
            return self.judge_post()
        if path.startswith("/api/public/"):
            return self.public_post(path.removeprefix("/api/public/"))
        if not self.host_ok():
            return self.send(403, {"error": "Authorized same-origin request required"})
        token_ok = self.authorized()
        user = None if token_ok else self.owner()
        if not token_ok and not user:
            return self.send(403, {"error": "Authorized same-origin request required"})
        workos_needed = self.server.workos_only
        if path != "/api/jobs":
            return self.send(404, {"error": "Not found"})
        try:
            request = self.body(1000000)
            if not isinstance(request.get("operation"), str) or not isinstance(
                request.get("data", {}), dict
            ):
                raise LGMError("Invalid operation request")
            operation = request["operation"]
            if workos_needed and operation in REPAIR_DECISIONS and not user:
                user = self.owner()
                if not user:
                    return self.send(
                        403,
                        {
                            "error": "Repairs on this desk are approved through WorkOS: sign in as an approver"
                        },
                    )
            if self.server.step_up and user and operation == "apply":
                return self.send(
                    403,
                    {
                        "error": "Each repair needs its own fresh sign-in: use Approve on the repair."
                    },
                )
            if user and operation not in OWNER_OPERATIONS:
                return self.send(
                    403,
                    {
                        "error": "Owner sign-in can approve, decline or answer the morning note, nothing else"
                    },
                )
            # Who decided is set here, never taken from the request body.
            data = {
                k: v for k, v in request.get("data", {}).items() if k != "approved_by"
            }
            role = None
            if user and operation in OWNER_OPERATIONS:
                try:
                    trusted, role = self.server.approver(user["uid"])
                except Exception:
                    return self.send(
                        503,
                        {
                            "error": "WorkOS could not confirm your role just now. Nothing was changed."
                        },
                    )
                if not trusted:
                    self.server.refuse(user, role, operation, data.get("run_id"))
                    return self.send(
                        403,
                        {
                            "error": f"WorkOS no longer lists you as {self.server.approver_role or 'the owner'} here. Nothing was changed."
                        },
                    )
            if operation in OWNER_OPERATIONS:
                data["approved_by"] = (
                    dict(
                        {"user_id": user["uid"], "name": user["name"], "via": "workos"},
                        **({"role": role} if role else {}),
                    )
                    if user
                    else {"name": "Operator", "via": "token"}
                )
            job = self.server.job(operation, data)
            return self.send(202, job)
        except (LGMError, ValueError) as error:
            return self.send(400, {"error": str(error)})


def nights_app(settings):
    """The owner-nights store and env on this Sprite (LGM_OWNER_NIGHTS_STATE/_ENV), or None.
    A broken nights config never stops the desk: it says so and decides its own runs only."""
    state, env = (
        settings.get("LGM_OWNER_NIGHTS_STATE"),
        settings.get("LGM_OWNER_NIGHTS_ENV"),
    )
    if not state or not env:
        return None
    from .app import Application
    from .platform_gate import load_settings

    try:
        return Application(Path(state), load_settings(Path(env)))
    except Exception as error:
        why = str(error) if isinstance(error, LGMError) else type(error).__name__
        print("Owner nights not decidable on this desk:", why, flush=True)
        return None


def serve(app, host="127.0.0.1", port=8080):
    server = IncidentServer(
        (host, port),
        app,
        app.settings.get("LGM_UI_TOKEN"),
        app.settings.get("LGM_PUBLIC_ORIGIN"),
        app.settings.get("LGM_PUBLIC_HOSTS", "").split(","),
        app.settings.get("LGM_FEATURED_RECEIPT", FEATURED_RECEIPT),
        # LGM_DESK_SEED= (empty) turns the committed seed off.
        app.settings.get("LGM_DESK_SEED", SEED_DIR) or None,
        nights_app(app.settings),
    )
    print(f"Last Good Machine: http://{host}:{server.server_port}", flush=True)
    print("Evidence mode:", app.backend.kind, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
