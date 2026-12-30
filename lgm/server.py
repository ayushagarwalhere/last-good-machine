"""Small incident server. Private API; serialized background work; no voice approvals."""

import base64
import hmac
import json
import secrets
import threading
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .common import LGMError, identifier, now
from .questions import answer

STATIC = Path(__file__).parent / "web"


class IncidentServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, app, token=None, public_origin=None):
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
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lgm")
        self.queue_lock = threading.Lock()
        super().__init__(address, Handler)

    def server_close(self):
        self.executor.shutdown(wait=True, cancel_futures=True)
        super().server_close()

    def job(self, operation, data):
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
                self.app.store.put("job", key, job)

        self.executor.submit(work)
        return job

    def dispatch(self, operation, data):
        app, controller = self.app, self.app.controller
        run_id = data.get("run_id")
        if operation == "sample":
            return app.sample()
        if operation == "investigate":
            return controller.investigate(run_id)
        if operation == "rewind":
            return controller.preview_rewind(run_id)
        if operation == "propose":
            return (
                controller.verify_repair(run_id, data["proposal"])
                if data.get("proposal")
                else app.propose(run_id)
            )
        if operation == "apply":
            return controller.apply(run_id, data["proposal_id"])
        if operation == "refresh":
            return app.memory.refresh()
        if operation == "disable":
            app.memory.disable(data["incident_id"])
            return {"status": "disabled_at_authority", "refresh_required": True}
        if operation == "guard":
            return app.try_guard(data["command"], run_id)
        if operation == "night_two":
            return app.night_two(run_id)
        if operation == "publish":
            return controller.retry_memory(run_id)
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
            question = app.speech.transcribe(audio, data["content_type"])
            response = answer(app.store.get("run", run_id), question)
            if data.get("speak"):
                spoken = app.speech.speak(response["answer"])
                response["audio"] = base64.b64encode(spoken["body"]).decode()
                response["audio_type"] = spoken["content_type"]
            return response
        raise LGMError("Unknown operation")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # No request bodies, access tokens, incident questions, or signed URLs in logs.
        return

    def host_ok(self):
        host = self.headers.get("Host", "")
        if self.server.local:
            return host in {
                f"127.0.0.1:{self.server.server_port}",
                f"localhost:{self.server.server_port}",
            }
        return host == urllib.parse.urlsplit(self.server.public_origin).netloc

    def authorized(self):
        header = self.headers.get("Authorization", "")
        origin = self.headers.get("Origin")
        expected = self.server.public_origin or "http://" + self.headers.get("Host", "")
        return (not origin or origin == expected) and hmac.compare_digest(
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

    def do_POST(self):
        if not self.host_ok() or not self.authorized():
            return self.send(403, {"error": "Authorized same-origin request required"})
        if urllib.parse.urlsplit(self.path).path != "/api/jobs":
            return self.send(404, {"error": "Not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 1000000:
                raise LGMError("Request body is empty or too large")
            request = json.loads(self.rfile.read(length))
            if (
                not isinstance(request, dict)
                or not isinstance(request.get("operation"), str)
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
    )
    print(f"Last Good Machine: http://{host}:{server.server_port}", flush=True)
    print("Evidence mode:", app.backend.kind, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
