"""Small incident server. Private token API; serialized background work; no voice approvals.

A narrow public read-only API (/api/public/*) serves judges without a token: redacted
views, rate-limited reads, and a disposable local drill. It never touches the featured run.
"""

import base64
import hashlib
import hmac
import json
import re
import secrets
import shutil
import threading
import time
import urllib.parse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .common import LGMError, identifier, now
from .integrations import REFUSAL_LINE, approval_request, keyterms
from .questions import answer
from .store import Store

try:
    from .drill import run_drill
    from .fixture import DRILL_OPTIONS
except ImportError:  # the drill is optional; the public desk works without it
    run_drill, DRILL_OPTIONS = None, []

STATIC = Path(__file__).parent / "web"


def ticket(text):
    return hashlib.sha256(text.encode()).hexdigest()


# Read-only operations answer inline so they never wait behind a long queued job.
INLINE = {"ask", "guard", "search", "voice"}
MAX_AUDIO = 250 * 1024
HOUR, DAY = 3600, 86400
# (scope, limit, window seconds). "client" is the rightmost X-Forwarded-For entry (appended by
# the Sprite proxy, so a visitor can't spoof it), else the TCP peer.
LIMITS = {
    "ask": [("all", 1000, HOUR), ("client", 120, HOUR)],  # local and free
    "search": [("all", 120, HOUR), ("client", 30, HOUR)],
    "guard": [("all", 120, HOUR), ("client", 30, HOUR)],
    "voice": [("all", 100, DAY), ("client", 10, DAY)],
    "drill": [("all", 6, HOUR), ("all", 40, DAY)]  # peer IP is unreliable behind the Sprite proxy,
}
LIMIT_MESSAGE = "Public demo limit reached. The recorded night and its receipts stay available."
# Deepgram spend caps per day across all visitors (prerecorded STT seconds, TTS characters).
VOICE_SECONDS_PER_DAY, TTS_CHARS_PER_DAY = 15 * 60, 15000
MIN_AUDIO = 2048
VOICE_LIMIT_MESSAGE = "Today's voice minutes are used up. Here's the recorded morning briefing instead."
DROP_KEYS = re.compile(
    r"token|secret|password|api_?key|connection|authorization|cookie|client_?ip|remote_addr|^raw|provider_body|^headers$|^_box_record_id$|^state_dir$",
    re.I,
)
HOST_PATH = re.compile(
    r"(?<![A-Za-z0-9])[A-Za-z]:[\\/][^\s\"']*|/(?:home|Users|root|tmp|var|etc|opt|srv|mnt|private)/[^\s\"']*"
)
PUBLIC_OPERATIONS = INLINE | {"drill"}
BOX_VIEW_SECONDS = 300
BOX_NOTE = "Box links open only for the Box account owner; nothing in Box is shared publicly."


class Limited(LGMError):
    def __init__(self, message, **extra):
        super().__init__(message)
        self.extra = {k: v for k, v in extra.items() if v}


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
                limit - sum(1 for t in self.hits.get((operation, scope, window, ""), ()) if t > at - window)
                for scope, limit, window in LIMITS[operation]
                if scope == "all"
            )


class IncidentServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, app, token=None, public_origin=None, public_hosts=()):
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
            | {str(app.root), str(app.root).replace("\\", "/")},
            key=len,
            reverse=True,
        )
        self.featured_id = settings.get("LGM_FEATURED_RUN") or None
        self.drill_off = settings.get("LGM_DRILL_OFF") == "1"
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lgm")
        self.drill_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lgm-drill")
        self.queue_lock = threading.Lock()
        self.limiter = Limiter()
        self.drills = {}
        # Box public view costs ~6 Sprite execs: refreshed in the background, never per request.
        self.box_view, self.box_view_at, self.box_refreshing = None, 0, False
        self.box_view_file = app.root / "public-box-view.json"
        self.health_file = app.root / "public-health.json"
        self.health_lock = threading.Lock()
        self.health = self.load_json(self.health_file) or {}
        # Survive Box gateway 500s and restarts: start from the last good view on disk.
        self.box_view = self.load_json(self.box_view_file)
        if self.box_view:
            self.box_view["stale"] = True  # last good view from disk until the next successful read
        self.voice_day, self.voice_seconds, self.tts_chars = None, 0.0, 0
        self.voice_lock = threading.Lock()
        # Audio tickets: TTS only for sha256 of lines LGM itself wrote, never visitor text.
        self.tickets = {ticket(REFUSAL_LINE)}
        self.headers_logged = False
        self.recover()
        super().__init__(address, Handler)

    @staticmethod
    def load_json(path):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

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
            connectors.setdefault(name, {"ok": None, "detail": "not used since the desk started"})
        return {
            "connectors": connectors,
            "features": features,
            "featured_run": bool(self.featured()),
            "drill_enabled": self.drill_enabled(),
            "generated_at": now(),
        }

    def voice_budget(self, seconds=0.0, chars=0, check_only=False):
        """Daily Deepgram meter. Returns False when the day's cap is reached."""
        with self.voice_lock:
            day = time.strftime("%Y-%m-%d")
            if day != self.voice_day:
                self.voice_day, self.voice_seconds, self.tts_chars = day, 0.0, 0
            if check_only:
                return self.voice_seconds < VOICE_SECONDS_PER_DAY and self.tts_chars < TTS_CHARS_PER_DAY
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
        self.executor.shutdown(wait=True, cancel_futures=True)
        self.drill_executor.shutdown(wait=True, cancel_futures=True)
        super().server_close()

    def job(self, operation, data):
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
        if operation == "apply":
            return app.apply(run_id, data["proposal_id"])
        if operation == "refresh":
            return app.memory.refresh()
        if operation == "disable":
            app.memory.disable(data["incident_id"])
            self.box_view_at = 0  # the Box guard line changed; refresh the cached public view
            return {"status": "disabled_at_authority", "refresh_required": True}
        if operation == "guard":
            return app.try_guard(data["command"], run_id)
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
        if operation == "search":
            return app.retrieval.search(data["query"], app.backend.kind)
        if operation == "reuse":
            return app.reuse(run_id, data["incident_id"])
        if operation == "ask":
            return answer(app.store.get("run", run_id), data["question"])
        if operation == "voice":
            if not app.speech:
                raise LGMError(
                    "Connect Deepgram on the controller first. Typed questions work now."
                )
            audio = base64.b64decode(data["audio"], validate=True)
            if not MIN_AUDIO <= len(audio) <= MAX_AUDIO:
                raise LGMError("Voice clips must be between 2 KB and 250 KB")
            run = app.store.get("run", run_id)
            full = getattr(app.speech, "transcribe_full", None)
            question, seconds, *heard = (
                full(audio, data["content_type"], keyterms=keyterms(run), intents=True) if full
                else (app.speech.transcribe(audio, data["content_type"]), 0.0)
            )
            intents = list(heard[0]) if heard else []
            self.voice_budget(seconds=seconds)
            if approval_request(question, intents):
                # Voice can ask, never approve: refuse out loud and keep a receipt.
                receipt = {"question": question[:300], "intents": intents, "refused": True, "at": now()}
                app.store.event("voice", "voice_refusal", receipt)
                response = dict(receipt, answer=REFUSAL_LINE, intent=intents[0] if intents else None, executed=False)
                response.update(self.spoken(REFUSAL_LINE, "alarm"))
                return response
            response = dict(answer(run, question), intents=intents)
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
        return dict(timing, audio=base64.b64encode(path.read_bytes()).decode(), audio_type="audio/mpeg")

    # Public read-only desk: no token, redacted, rate-limited, never the operator queue.
    def public(self, value):
        return redact(value, self.secret_values)

    def featured(self):
        if self.featured_id:
            return self.app.store.get("run", self.featured_id)
        runs = [r for r in self.app.store.list("run") if "drill" not in r]
        return max(runs, key=lambda r: r.get("created_at", ""), default=None)

    def box_summary(self, run):
        incident = (run or {}).get("incident") or {}
        if not incident.get("id") or not hasattr(self.app.authority, "public_view"):
            return None
        stale = time.monotonic() - self.box_view_at > BOX_VIEW_SECONDS
        if stale and not self.box_refreshing:
            self.box_refreshing = True

            def work():
                try:
                    view = self.app.authority.public_view(incident["id"])
                    self.box_view = dict(self.public(view), note=BOX_NOTE, refreshed_at=now())
                    self.box_view_file.write_text(json.dumps(self.box_view), encoding="utf-8")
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
        path = self.app.briefing_path(incident["id"]) if incident.get("id") else None
        return path if path and path.is_file() else None

    def drill_options(self):
        return [{"id": o["id"], "label": o["label"]} for o in DRILL_OPTIONS]

    def public_summary(self):
        run = self.featured()
        live = run is not None and run.get("backend") not in {None, "local-simulation"}
        features = self.app.status()["features"]
        busy = any(d["status"] in {"queued", "running"} for d in self.drills.values())
        return {
            "featured": self.public(self.app.view(run["id"])) if run else None,
            "evidence": "sprite-live" if live else "sample-replay",
            "box": self.box_summary(run),
            "briefing": "/api/public/briefing.mp3" if self.briefing_file(run) else None,
            "features": {
                "box": getattr(self.app.authority, "kind", "").startswith("box"),
                **features,
            },
            "drill": {
                "enabled": self.drill_enabled(),
                "busy": busy,
                "options": self.drill_options(),
                "left_this_hour": max(0, self.limiter.left("drill")),
            },
        }

    def patdown(self):
        """The cached pat-down from `lgm cloud pat-down`; never runs a search per request."""
        path = self.app.root / "patdown.json"
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        keep = ("name", "checked", "files_scanned", "env_vars_scanned", "truncated", "patterns", "counts", "hits", "error")
        return self.public(
            {
                "checked_at": data["checked_at"],
                "sprites": [{k: s[k] for k in keep if k in s} for s in data["sprites"]],
            }
        )

    def drill_enabled(self):
        return bool(run_drill and DRILL_OPTIONS and not self.drill_off)

    def public_operation(self, operation, data, client):
        if operation == "drill":
            return self.start_drill(data.get("option"), client)
        field = {"ask": "question", "search": "query", "guard": "command"}.get(operation)
        if field and not (
            isinstance(data.get(field), str) and 1 <= len(data[field].strip()) <= 500
        ):
            raise LGMError("Send a short " + field)
        if operation == "voice" and not (
            isinstance(data.get("audio"), str)
            and isinstance(data.get("content_type"), str)
            and data["content_type"].startswith("audio/")
        ):
            raise LGMError("Send base64 audio and an audio/* content type")
        run = self.featured()
        if not run and operation != "search":
            raise LGMError("No recorded night is featured yet")
        if operation == "voice" and not self.voice_budget(check_only=True):
            raise Limited(VOICE_LIMIT_MESSAGE, fallback_audio="/api/public/briefing.mp3")
        if not self.limiter.allow(operation, client):
            raise Limited(
                LIMIT_MESSAGE,
                fallback_audio="/api/public/briefing.mp3" if operation == "voice" else None,
            )
        safe = {k: data[k] for k in ("question", "query", "command", "audio", "content_type", "speak") if k in data}
        connector = {"search": "pinecone", "voice": "deepgram"}.get(operation)
        try:
            result = self.dispatch(operation, dict(safe, run_id=run["id"] if run else None))
        except Exception as error:
            if connector:
                self.mark(connector, False, type(error).__name__)
            raise
        if operation == "search" and self.app.semantic:
            self.mark("pinecone", result.get("mode") == "pinecone", result.get("note"))
        elif operation == "voice":
            self.mark("deepgram", True)
        if operation == "search":
            for hit in result.get("results", []):
                hit["authorizes_repair"] = False
        audio = result.pop("audio", None)  # base64 speech must not pass the path scrubber
        result = self.public(result)
        if audio:
            result["audio"] = audio
        return result

    def start_drill(self, option, client):
        if not self.drill_enabled():
            raise LGMError("The live drill is switched off. Watch the recorded night instead.")
        if option not in {o["id"] for o in DRILL_OPTIONS}:
            raise LGMError("Pick one of the listed drill options")
        with self.queue_lock:
            running = [k for k, d in self.drills.items() if d["status"] in {"queued", "running"}]
            if running:
                raise Busy("Someone else is breaking it right now. Watch theirs.", watch=running[0])
            if not self.limiter.allow("drill", client):
                done = [d for d in self.drills.values() if d["status"] == "complete"]
                last = max(done, key=lambda d: d.get("finished_at", ""), default=None)
                raise Limited(
                    "You've used this hour's tries. Here's the last one.",
                    cached=last and {k: last[k] for k in ("id", "status", "option", "result") if k in last},
                )
            key = identifier("drill")
            drill = {"id": key, "status": "queued", "option": option, "started_at": now()}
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
                    run = dict(run, events=Store(stores[0] / "controller").events(run["id"]))
                drill["result"], status = self.public(run), "complete"
            except Exception as error:
                status = "failed"
                drill["error"] = str(error) if isinstance(error, LGMError) else "The drill failed"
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
            print("public request header names:", sorted(self.headers.keys()), flush=True)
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

    def authorized(self):
        header = self.headers.get("Authorization", "")
        return self.same_origin() and hmac.compare_digest(
            header, "Bearer " + self.server.token
        )

    def send(self, code, body, content_type="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self' blob: data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.host_ok():
            return self.send(403, {"error": "Unexpected host"})
        path = urllib.parse.urlsplit(self.path).path
        files = {
            "/": ("index.html", "text/html; charset=utf-8"),
            "/style.css": ("style.css", "text/css; charset=utf-8"),
            "/app.js": ("app.js", "text/javascript; charset=utf-8"),
        }
        if path in files:
            file, mime = files[path]
            return self.send(200, (STATIC / file).read_bytes(), mime)
        static = {".json": "application/json", ".ttf": "font/ttf", ".txt": "text/plain; charset=utf-8"}
        name = path.lstrip("/")
        if (
            Path(name).suffix in static
            and re.fullmatch(r"(?:fonts/)?[A-Za-z0-9][A-Za-z0-9._-]*", name)
            and (STATIC / name).is_file()
        ):
            # Fixed folder, no "..": replay.json, the OFL font and its licence.
            return self.send(200, (STATIC / name).read_bytes(), static[Path(name).suffix])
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
        if path == "/api/public/health":
            return self.send(200, self.server.public(self.server.health_summary()))
        if path == "/api/public/patdown":
            try:
                report = self.server.patdown()
            except (OSError, ValueError, KeyError, TypeError):
                return self.send(404, {"error": "The pat-down record is unreadable"})
            if not report:
                return self.send(404, {"error": "Nobody has patted the Sprites down yet"})
            return self.send(200, report)
        if path == "/api/public/briefing.mp3":
            briefing = self.server.briefing_file(self.server.featured())
            if not briefing:
                return self.send(404, {"error": "No morning briefing yet"})
            return self.send(200, briefing.read_bytes(), "audio/mpeg")
        if path.startswith("/api/public/drill/"):
            drill = self.server.drills.get(path.rsplit("/", 1)[-1])
            if not drill:
                return self.send(404, {"error": "Drill not found"})
            return self.send(200, {k: drill[k] for k in ("id", "status", "option", "result", "error") if k in drill})
        if path == "/api/session":
            return self.send(
                200,
                {"token": self.server.token}
                if self.server.local
                else {"token_required": True},
            )
        if not self.authorized():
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
        except Exception as error:
            return self.send(500, {"error": "That didn't work. Please try again in a minute."})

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
        if path.startswith("/api/public/"):
            return self.public_post(path.removeprefix("/api/public/"))
        if not self.host_ok() or not self.authorized():
            return self.send(403, {"error": "Authorized same-origin request required"})
        if path != "/api/jobs":
            return self.send(404, {"error": "Not found"})
        try:
            request = self.body(1000000)
            if (
                not isinstance(request.get("operation"), str)
                or not isinstance(request.get("data", {}), dict)
            ):
                raise LGMError("Invalid operation request")
            job = self.server.job(request["operation"], request.get("data", {}))
            return self.send(202, job)
        except (LGMError, ValueError) as error:
            return self.send(400, {"error": str(error)})


def serve(app, host="127.0.0.1", port=8080):
    server = IncidentServer(
        (host, port),
        app,
        app.settings.get("LGM_UI_TOKEN"),
        app.settings.get("LGM_PUBLIC_ORIGIN"),
        app.settings.get("LGM_PUBLIC_HOSTS", "").split(","),
    )
    print(f"Last Good Machine: http://{host}:{server.server_port}", flush=True)
    print("Evidence mode:", app.backend.kind, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
