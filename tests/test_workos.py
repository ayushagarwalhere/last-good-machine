"""WorkOS through the connector: audit schemas/events, AuthKit PKCE sign-in, owner gating."""

import base64
import hashlib
import http.client
import json
import tempfile
import threading
import time
import unittest
import urllib.parse
from pathlib import Path

from lgm.app import Application
from lgm.common import LGMError
from lgm.integrations import AGENT, AUDIT_SCHEMAS, WorkOS, audit_events, pkce_pair
from lgm.server import IncidentServer
from lgm.store import Store

TOKEN = "w" * 40
OWNER = "user_owner01"


PORTAL = "https://setup.workos.com/portal/launch?fake=bearer-1"


class FakeGateway:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail
        self.user = {"id": OWNER, "first_name": "Daksh", "email": "d@example.com"}
        self.role, self.role_down = "admin", False
        self.auth_age, self.claims = 5, {}

    def json(self, query, connection, method, path, payload=None, headers=None):
        self.calls.append((query, connection, method, path, payload, headers or {}))
        if self.fail:
            raise LGMError("connector down")
        if path.endswith("/schemas"):
            return {"object": "audit_log_schema", "version": 2}
        if path.startswith("/user_management/organization_memberships?"):
            if self.role_down:
                raise LGMError("connector down")
            query = dict(urllib.parse.parse_qsl(path.partition("?")[2]))
            member = {
                "organization_id": query["organization_id"],
                "user_id": query["user_id"],
                "status": "active",
                "role": {"slug": self.role},
            }
            return {"data": [member] if self.role else []}
        if path == "/user_management/authenticate":
            claims = dict(
                {
                    "iss": "https://api.workos.com/user_management/client_1",
                    "sub": self.user["id"],
                    "sid": "session_1",
                    "auth_time": int(time.time()) - self.auth_age,
                },
                **self.claims,
            )
            body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode()
            return {
                "user": self.user,
                "access_token": "h." + body.rstrip("=") + ".sig",
                "authentication_method": "Password",
            }
        if path == "/portal/generate_link":
            return {"link": PORTAL}
        if path == "/audit_logs/exports":
            return {"id": "export_1", "state": "pending", "created_at": "x"}
        if path.startswith("/audit_logs/exports/"):
            return {"id": "export_1", "state": "ready", "url": "https://csv.example/x"}
        return {"success": True}


def workos(gateway, root=None):
    return WorkOS(
        gateway,
        "conn-w",
        "org_1",
        "client_1",
        Path(root) / "count.json" if root else None,
    )


class AuditLogs(unittest.TestCase):
    def test_schemas_for_every_action(self):
        g = FakeGateway()
        versions = workos(g).create_schemas()
        self.assertEqual(set(versions), set(AUDIT_SCHEMAS))
        for _, conn, method, path, payload, _ in g.calls:
            self.assertEqual((conn, method), ("conn-w", "POST"))
            self.assertRegex(path, r"^/audit_logs/actions/[a-z._]+/schemas$")
            self.assertEqual(len(payload["targets"]), 1)
            self.assertEqual(payload["metadata"]["type"], "object")

    def test_emit_is_idempotent_and_counted(self):
        g = FakeGateway()
        with tempfile.TemporaryDirectory() as tmp:
            w = workos(g, tmp)
            target = {"id": "proposal-1", "type": "repair"}
            for _ in range(2):
                w.emit(
                    "repair.proposed",
                    {"id": "a", "type": "agent"},
                    [target],
                    {"run_id": "run-1", "junk": "x"},
                )
            keys = [c[5]["Idempotency-Key"] for c in g.calls]
            self.assertEqual(keys[0], keys[1])
            self.assertEqual(
                keys[0],
                WorkOS.idempotency_key("run-1", "repair.proposed", "proposal-1"),
            )
            self.assertNotEqual(
                keys[0],
                WorkOS.idempotency_key("run-1", "repair.approved", "proposal-1"),
            )
            body = g.calls[0][4]
            self.assertEqual(body["organization_id"], "org_1")
            self.assertEqual(
                set(body["event"])
                >= {"action", "occurred_at", "actor", "targets", "context"},
                True,
            )
            self.assertNotIn("junk", body["event"]["metadata"])
            self.assertEqual(w.summary()["events"], 2)
        with self.assertRaises(LGMError):
            workos(g).emit("made.up", {}, [target], {})

    def test_journal_events_map_to_actions(self):
        self.assertEqual(
            audit_events("investigation", "r", {"id": "i", "tests_used": 9})[0][0],
            "checkpoint.forked",
        )
        self.assertEqual(
            audit_events(
                "action_not_executed",
                "r",
                {"status": "blocked", "input": {"command": "rm x"}},
            )[0][0],
            "guard.blocked",
        )
        self.assertEqual(
            audit_events("action_not_executed", "r", {"status": "review_required"}), []
        )
        self.assertEqual(
            audit_events(
                "fresh_session_guard",
                "r",
                {"guard": {"decision": "block"}, "action": {}},
            )[0][0],
            "guard.blocked",
        )
        self.assertEqual(
            audit_events("repair_proposal", "r", {"id": "p"})[0][0], "repair.proposed"
        )
        self.assertEqual(audit_events("application", "r", {"status": "failed"}), [])
        approved = audit_events(
            "application",
            "r",
            {"status": "applied", "proposal_id": "p"},
            {"approved_by": {"user_id": OWNER, "name": "Daksh", "via": "workos"}},
        )[0]
        self.assertEqual(
            (approved[0], approved[1]["id"], approved[1]["type"]),
            ("repair.approved", OWNER, "user"),
        )
        declined = audit_events(
            "declined",
            "r",
            {"reason": "no"},
            {"declined_by": {"name": "Operator", "via": "token"}},
        )[0]
        self.assertEqual(
            (declined[0], declined[1]["type"]), ("repair.declined", "operator")
        )

    def test_agent_decisions_credit_the_agent(self):
        declined = audit_events("declined", "r", {"reason": "no"}, {})[0]
        self.assertEqual(
            (declined[1]["id"], declined[1]["type"], declined[3]["decided_by"]),
            ("lgm-controller", "agent", "agent"),
        )
        applied = audit_events("application", "r", {"status": "applied"}, {})[0]
        self.assertEqual(
            (applied[1]["type"], applied[3]["decided_by"]), ("agent", "agent")
        )
        token = audit_events(
            "application",
            "r",
            {"status": "applied"},
            {"approved_by": {"name": "Operator", "via": "token"}},
        )[0]
        self.assertEqual(
            (token[1]["type"], token[3]["decided_by"]), ("operator", "operator")
        )
        owner = audit_events(
            "application",
            "r",
            {"status": "applied"},
            {
                "approved_by": {
                    "user_id": OWNER,
                    "via": "workos",
                    "proposal_sha256": "abc",
                    "auth_age_s": 11,
                }
            },
        )[0]
        self.assertEqual(
            (owner[1]["type"], owner[3]["decided_by"], owner[3]["auth_age_s"]),
            ("user", "owner", "11"),
        )

    def test_schema_versions_are_stored_and_sent(self):
        g = FakeGateway()
        with tempfile.TemporaryDirectory() as tmp:
            w = workos(g, tmp)
            w.emit(
                "repair.proposed",
                AGENT,
                [{"id": "p", "type": "repair"}],
                {"run_id": "r", "decided_by": "agent"},
            )
            self.assertEqual(g.calls[-1][4]["event"]["version"], 1)
            self.assertNotIn("decided_by", g.calls[-1][4]["event"]["metadata"])
            w.create_schemas()
            again = workos(g, tmp)  # a restart reads the stored versions back
            again.emit(
                "repair.proposed",
                AGENT,
                [{"id": "p", "type": "repair"}],
                {"run_id": "r", "decided_by": "agent"},
            )
            event = g.calls[-1][4]["event"]
            self.assertEqual(event["version"], w.versions["repair.proposed"])
            self.assertEqual(event["metadata"]["decided_by"], "agent")

    def test_failure_never_breaks_the_journal(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "s")
            w = workos(FakeGateway(fail=True), tmp)
            store.listeners.append(w.observe)
            store.put("run", "run-1", {"id": "run-1"})
            store.event("run-1", "repair_proposal", {"id": "p"})
            kinds = [
                (e["kind"], e["body"].get("status")) for e in store.events("run-1")
            ]
            self.assertEqual(
                kinds, [("repair_proposal", None), ("workos_audit", "failed")]
            )
            store.listeners.append(lambda *a: 1 / 0)
            store.event("run-1", "check", {})  # a crashing listener is swallowed too

    def test_sample_night_emits_through_app(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Application(Path(tmp), {})
            g = FakeGateway()
            app.workos = workos(g, tmp)
            app.store.listeners.append(app.workos.observe)
            run = app.sample()
            run = app.controller.investigate(run["id"])
            actions = [
                c[4]["event"]["action"] for c in g.calls if c[3] == "/audit_logs/events"
            ]
            self.assertIn("checkpoint.forked", actions)

    def test_export(self):
        g = FakeGateway()
        result = workos(g).export(wait=2)
        self.assertEqual(
            (result["state"], result["url"]), ("ready", "https://csv.example/x")
        )
        made = g.calls[0][4]
        self.assertEqual(set(made), {"organization_id", "range_start", "range_end"})


class PKCE(unittest.TestCase):
    def test_pair(self):
        verifier, challenge = pkce_pair()
        self.assertTrue(43 <= len(verifier) <= 128)
        self.assertRegex(verifier, r"^[A-Za-z0-9_-]+$")
        expected = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .rstrip(b"=")
            .decode()
        )
        self.assertEqual(challenge, expected)
        self.assertNotEqual(pkce_pair()[0], verifier)

    def test_authorize_url(self):
        url = workos(FakeGateway()).authorize_url(
            "https://desk/auth/callback", "st", "ch"
        )
        parts = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(parts.query))
        self.assertEqual(
            parts.netloc + parts.path, "api.workos.com/user_management/authorize"
        )
        self.assertEqual(
            q,
            {
                "client_id": "client_1",
                "redirect_uri": "https://desk/auth/callback",
                "response_type": "code",
                "code_challenge": "ch",
                "code_challenge_method": "S256",
                "provider": "authkit",
                "state": "st",
            },
        )


class OwnerSignIn(unittest.TestCase):
    owner = OWNER
    extra = {}

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        settings = dict(
            {"LGM_OWNER_USER_ID": self.owner} if self.owner else {}, **self.extra
        )
        self.app = Application(Path(self.temp.name), settings)
        self.gateway = FakeGateway()
        self.app.workos = workos(self.gateway, self.temp.name)
        self.server = IncidentServer(("127.0.0.1", 0), self.app, TOKEN)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.host = f"127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def call(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection(self.host, timeout=10)
        data = json.dumps(body).encode() if body is not None else None
        conn.request(method, path, data, {"Host": self.host, **(headers or {})})
        response = conn.getresponse()
        payload = response.read()
        conn.close()
        return response, payload

    def sign_in(self):
        response, _ = self.call("GET", "/auth/login")
        self.assertEqual(response.status, 302)
        location = urllib.parse.urlsplit(response.getheader("Location"))
        query = dict(urllib.parse.parse_qsl(location.query))
        self.assertEqual(query["redirect_uri"], f"http://{self.host}/auth/callback")
        verifier = self.server.logins[query["state"]][0]
        self.assertEqual(
            query["code_challenge"],
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .rstrip(b"=")
            .decode(),
        )
        response, body = self.call(
            "GET",
            "/auth/callback?"
            + urllib.parse.urlencode({"code": "c1", "state": query["state"]}),
        )
        exchange = next(
            c for c in self.gateway.calls if c[3] == "/user_management/authenticate"
        )[4]
        self.assertEqual(
            exchange,
            {
                "client_id": "client_1",
                "grant_type": "authorization_code",
                "code": "c1",
                "code_verifier": verifier,
            },
        )
        self.assertNotIn(query["state"], self.server.logins)  # one use only
        return response, body

    def test_owner_session_cookie_and_gating(self):
        response, _ = self.sign_in()
        self.assertEqual(response.status, 303)
        cookie = response.getheader("Set-Cookie")
        for flag in ("Secure", "HttpOnly", "SameSite=Lax", "Path=/"):
            self.assertIn(flag, cookie)
        session = cookie.split(";")[0]
        me = json.loads(self.call("GET", "/auth/me", headers={"Cookie": session})[1])
        self.assertEqual((me["signed_in"], me["name"]), (True, "Daksh"))
        # A session can approve/decline and answer the note; everything else still needs the token.
        r, _ = self.call(
            "POST", "/api/jobs", {"operation": "sample"}, {"Cookie": session}
        )
        self.assertEqual(r.status, 403)
        r, body = self.call(
            "POST",
            "/api/jobs",
            {
                "operation": "decline",
                "data": {"run_id": "run-missing", "approved_by": {"name": "Mallory"}},
            },
            {"Cookie": session},
        )
        self.assertEqual(r.status, 202)
        # ...and answer the morning note.
        for operation, data in (
            ("decide", {"run_id": "run-missing", "choice": "keep"}),
            ("boundary", {"path": "shared/x", "owner": "mine"}),
        ):
            r, _ = self.call(
                "POST",
                "/api/jobs",
                {"operation": operation, "data": data},
                {"Cookie": session},
            )
            self.assertNotEqual(
                r.status, 403, operation
            )  # past the gate (400 here is the missing run)
        r, _ = self.call(
            "POST", "/api/jobs", {"operation": "audit_export"}, {"Cookie": session}
        )
        self.assertEqual(r.status, 403)
        r, _ = self.call("POST", "/api/jobs", {"operation": "apply"})
        self.assertEqual(r.status, 403)
        r, _ = self.call(
            "POST",
            "/api/jobs",
            {"operation": "apply"},
            {"Cookie": session, "Origin": "https://evil.example"},
        )
        self.assertEqual(r.status, 403)

    def test_owner_apply_records_approver(self):
        run = self.app.sample()
        self.app.controller.investigate(run["id"])
        proposal = self.app.propose(run["id"])
        response, _ = self.sign_in()
        session = response.getheader("Set-Cookie").split(";")[0]
        r, body = self.call(
            "POST",
            "/api/jobs",
            {
                "operation": "apply",
                "data": {
                    "run_id": run["id"],
                    "proposal_id": proposal["id"],
                    "approved_by": {"name": "Mallory"},
                },
            },
            {"Cookie": session},
        )
        self.assertEqual(r.status, 202)
        job = json.loads(body)
        for _ in range(100):
            r, body = self.call(
                "GET", "/api/jobs/" + job["id"], headers={"Cookie": session}
            )
            if json.loads(body)["status"] not in {"queued", "running"}:
                break
            threading.Event().wait(0.1)
        self.assertEqual(json.loads(body)["status"], "complete")
        stored = self.app.store.get("run", run["id"])
        self.assertEqual(
            (stored["approved_by"]["name"], stored["approved_by"]["via"]),
            ("Daksh", "workos"),
        )
        public = self.server.public_summary()
        self.assertEqual(public["featured"]["approved_by"]["name"], "Daksh")
        self.assertNotIn("user_id", public["featured"]["approved_by"])

    def test_cookie_signature(self):
        cookie = self.server.session_cookie({"id": OWNER, "first_name": "Daksh"})
        self.assertEqual(self.server.session("lgm_session=" + cookie)["uid"], OWNER)
        payload, _, sig = cookie.rpartition(".")
        forged = (
            base64.urlsafe_b64encode(
                json.dumps({"uid": OWNER, "name": "x", "exp": 9999999999}).encode()
            )
            .decode()
            .rstrip("=")
        )
        self.assertIsNone(self.server.session("lgm_session=" + forged + "." + sig))
        self.assertIsNone(
            self.server.session("lgm_session=" + payload + "." + "0" * 64)
        )
        self.assertIsNone(
            self.server.session("lgm_session=" + cookie, at=10**11)
        )  # expired
        other = self.server.session_cookie({"id": "user_other", "first_name": "Eve"})
        self.assertIsNone(
            self.server.session("lgm_session=" + other)
        )  # signed, but not the owner

    def test_callback_state_checks(self):
        r, body = self.call("GET", "/auth/callback?code=c&state=never-issued")
        self.assertEqual(r.status, 400)
        self.assertIsNone(r.getheader("Set-Cookie"))
        self.call("GET", "/auth/login")
        state = next(iter(self.server.logins))
        verifier = self.server.logins[state][0]
        self.server.logins[state] = (verifier, 0, None)  # expired
        r, _ = self.call("GET", f"/auth/callback?code=c&state={state}")
        self.assertEqual(r.status, 400)
        self.assertFalse(
            any(c[3] == "/user_management/authenticate" for c in self.gateway.calls)
        )

    def test_not_the_owner(self):
        self.gateway.user = {"id": "user_stranger", "first_name": "Eve"}
        response, body = self.sign_in()
        self.assertEqual(response.status, 403)
        self.assertIsNone(response.getheader("Set-Cookie"))


class UnsetOwner(OwnerSignIn):
    owner = None

    def test_owner_session_cookie_and_gating(self):
        response, body = self.sign_in()
        self.assertEqual(response.status, 403)
        self.assertIsNone(response.getheader("Set-Cookie"))
        self.assertIn(b"LGM_OWNER_USER_ID=" + OWNER.encode(), body)
        # Even a correctly signed cookie is not trusted while no owner is configured.
        cookie = self.server.session_cookie({"id": OWNER, "first_name": "Daksh"})
        self.assertIsNone(self.server.session("lgm_session=" + cookie))

    test_owner_apply_records_approver = None
    test_cookie_signature = None
    test_not_the_owner = None


if __name__ == "__main__":
    unittest.main()


class RoleGate(OwnerSignIn):
    """LGM_WORKOS_APPROVER_ROLE: WorkOS membership decides, read live on every approval."""

    owner = None
    extra = {"LGM_WORKOS_APPROVER_ROLE": "admin", "LGM_REPAIR_APPROVAL": "workos"}
    test_owner_session_cookie_and_gating = None
    test_cookie_signature = None
    test_not_the_owner = None

    def pending(self):
        run = self.app.sample()
        self.app.controller.investigate(run["id"])
        return run, self.app.propose(run["id"])

    def apply(self, run, proposal, headers):
        return self.call(
            "POST",
            "/api/jobs",
            {
                "operation": "apply",
                "data": {"run_id": run["id"], "proposal_id": proposal["id"]},
            },
            headers,
        )

    def session(self):
        response, _ = self.sign_in()
        self.assertEqual(response.status, 303)
        return response.getheader("Set-Cookie").split(";")[0]

    def test_owner_apply_records_approver(self):
        run, proposal = self.pending()
        r, _ = self.apply(run, proposal, {"Cookie": self.session()})
        self.assertEqual(r.status, 202)
        for _ in range(100):
            stored = self.app.store.get("run", run["id"])
            if stored.get("approved_by"):
                break
            threading.Event().wait(0.1)
        self.assertEqual(
            {k: stored["approved_by"][k] for k in ("via", "role")},
            {"via": "workos", "role": "admin"},
        )
        approved = audit_events("application", run["id"], {"status": "applied"}, stored)
        self.assertEqual(approved[0][3]["status"], "workos:admin")
        self.assertEqual(approved[0][1]["id"], OWNER)

    def test_member_without_the_role_gets_no_session(self):
        self.gateway.role = "member"
        response, body = self.sign_in()
        self.assertEqual(response.status, 403)
        self.assertIsNone(response.getheader("Set-Cookie"))
        self.assertIn(b"role: member", body)

    def test_role_removed_in_workos_stops_the_next_click(self):
        run, proposal = self.pending()
        session = self.session()
        self.gateway.role = None  # removed from the organization after signing in
        r, body = self.apply(run, proposal, {"Cookie": session})
        self.assertEqual(r.status, 403)
        self.assertIsNone(self.app.store.get("run", run["id"]).get("approved_by"))
        refused = [
            e
            for e in self.app.store.events(run["id"])
            if e["kind"] == "approval_refused"
        ]
        self.assertEqual(len(refused), 1)
        mapped = audit_events("approval_refused", run["id"], refused[0]["body"])
        self.assertEqual(mapped[0][0], "repair.approval_refused")
        self.assertIn("role none, needs admin", mapped[0][3]["detail"])

    def test_workos_down_fails_closed(self):
        run, proposal = self.pending()
        session = self.session()
        self.gateway.role_down = True
        r, _ = self.apply(run, proposal, {"Cookie": session})
        self.assertEqual(r.status, 503)
        self.assertIsNone(self.app.store.get("run", run["id"]).get("approved_by"))

    def test_operator_token_cannot_approve_alone(self):
        run, proposal = self.pending()
        auth = {"Authorization": "Bearer " + TOKEN}
        r, body = self.apply(run, proposal, auth)
        self.assertEqual(r.status, 403)
        self.assertIn(b"WorkOS", body)
        r, _ = self.apply(run, proposal, dict(auth, Cookie=self.session()))
        self.assertEqual(r.status, 202)  # token plus a WorkOS approver is fine
        r, _ = self.call("POST", "/api/jobs", {"operation": "sample"}, auth)
        self.assertNotEqual(r.status, 403)  # everything else still works with the token

    def test_refusal_schema_exists(self):
        self.assertEqual(AUDIT_SCHEMAS["repair.approval_refused"], "repair")


class StepUp(OwnerSignIn):
    """LGM_REPAIR_APPROVAL=stepup: a fresh sign-in (max_age=0) bound to one repair, used once."""

    extra = {"LGM_REPAIR_APPROVAL": "stepup"}
    test_owner_apply_records_approver = None

    def pending(self):
        run = self.app.sample()
        self.app.controller.investigate(run["id"])
        self.app.propose(run["id"])
        return self.app.store.get("run", run["id"])

    def approve(self, run_id, before_callback=None):
        r, _ = self.call("GET", "/auth/login?approve=" + run_id)
        self.assertEqual(r.status, 302, _)
        query = dict(
            urllib.parse.parse_qsl(urllib.parse.urlsplit(r.getheader("Location")).query)
        )
        self.assertEqual(query["max_age"], "0")
        if before_callback:
            before_callback()
        return self.call(
            "GET",
            "/auth/callback?"
            + urllib.parse.urlencode({"code": "c", "state": query["state"]}),
        ) + (query["state"],)

    def wait_applied(self, run_id):
        for _ in range(100):
            stored = self.app.store.get("run", run_id)
            if stored.get("phase") == "repaired":
                return stored
            threading.Event().wait(0.1)
        return stored

    def test_fresh_sign_in_applies_once_with_metadata(self):
        run = self.pending()
        r, body, state = self.approve(run["id"])
        self.assertEqual(r.status, 200, body)
        self.assertIn(b"Approved", body)
        stored = self.wait_applied(run["id"])
        self.assertEqual(stored["phase"], "repaired")
        who = stored["approved_by"]
        self.assertEqual(
            (who["via"], who["step_up"], who["auth_method"]),
            ("workos", True, "Password"),
        )
        self.assertLessEqual(who["auth_age_s"], 300)
        self.assertEqual(len(who["proposal_sha256"]), 16)
        self.assertNotIn("access_token", json.dumps(stored))
        event = audit_events("application", run["id"], {"status": "applied"}, stored)[0]
        self.assertEqual((event[1]["type"], event[3]["decided_by"]), ("user", "owner"))
        self.assertEqual(event[3]["proposal_sha256"], who["proposal_sha256"])
        # The same state cannot be replayed.
        r, _ = self.call(
            "GET",
            "/auth/callback?" + urllib.parse.urlencode({"code": "c", "state": state}),
        )
        self.assertEqual(r.status, 400)

    def test_stale_or_missing_auth_time_is_refused(self):
        for age, claims in ((301, {}), (5, {"auth_time": None})):
            run = self.pending()
            self.gateway.auth_age, self.gateway.claims = age, claims
            r, body, _ = self.approve(run["id"])
            self.assertEqual(r.status, 400, body)
            self.assertEqual(
                self.app.store.get("run", run["id"])["phase"], "awaiting_approval"
            )
            kinds = [e["kind"] for e in self.app.store.events(run["id"])]
            self.assertIn("approval_refused", kinds)

    def test_non_member_step_up_is_journaled(self):
        # Round 6 night 9, 01:06 IST: this refusal was shown but not journaled against the run.
        self.server.approver_role, self.gateway.role = "admin", None
        run = self.pending()
        r, body, _ = self.approve(run["id"])
        self.assertEqual(r.status, 403, body)
        self.assertIn(b"role: not a member", body)
        refused = [
            e["body"]
            for e in self.app.store.events(run["id"])
            if e["kind"] == "approval_refused"
        ]
        self.assertEqual(
            (len(refused), refused[0]["role"]), (1, "not a member"), refused
        )
        self.assertEqual(
            audit_events("approval_refused", run["id"], refused[0])[0][0],
            "repair.approval_refused",
        )
        self.assertEqual(
            self.app.store.get("run", run["id"])["phase"], "awaiting_approval"
        )

    def test_changed_repair_is_refused(self):
        run = self.pending()

        def tamper():
            stored = self.app.store.get("run", run["id"])
            stored["proposals"][-1]["expected_state"] = "changed"
            self.app.store.put("run", run["id"], stored)

        r, body, _ = self.approve(run["id"], tamper)
        self.assertEqual(r.status, 400, body)
        self.assertIn(b"changed", body)
        self.assertEqual(
            self.app.store.get("run", run["id"])["phase"], "awaiting_approval"
        )

    def test_cookie_alone_cannot_apply(self):
        run = self.pending()
        response, _ = self.sign_in()
        cookie = response.getheader("Set-Cookie").split(";")[0]
        r, body = self.call(
            "POST",
            "/api/jobs",
            {
                "operation": "apply",
                "data": {
                    "run_id": run["id"],
                    "proposal_id": run["proposals"][-1]["id"],
                },
            },
            {"Cookie": cookie},
        )
        self.assertEqual(r.status, 403, body)

    def test_nothing_waiting(self):
        r, body = self.call("GET", "/auth/login?approve=run-nope")
        self.assertEqual(r.status, 409)


class AuditPortal(unittest.TestCase):
    owner, extra = OWNER, {}
    setUp, tearDown, call = OwnerSignIn.setUp, OwnerSignIn.tearDown, OwnerSignIn.call

    def test_redirects_fresh_link_without_storing_it(self):
        for _ in range(2):
            response, body = self.call("GET", "/audit/workos")
            self.assertEqual(response.status, 302)
            self.assertEqual(response.getheader("Location"), PORTAL)
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            self.assertEqual(body, b"")
        portal = [c for c in self.gateway.calls if c[3] == "/portal/generate_link"]
        self.assertEqual(len(portal), 2)  # minted per click, never cached
        self.assertEqual(
            portal[0][4], {"organization": "org_1", "intent": "audit_logs"}
        )
        _, public = self.call("GET", "/api/public")
        self.assertNotIn(b"bearer-1", public)
        for file in Path(self.temp.name).rglob("*"):
            if file.is_file():
                self.assertNotIn(b"bearer-1", file.read_bytes(), file.name)

    def test_rate_limited_per_client(self):
        for _ in range(5):
            self.assertEqual(self.call("GET", "/audit/workos")[0].status, 302)
        self.assertEqual(self.call("GET", "/audit/workos")[0].status, 429)

    def test_gateway_failure_is_a_plain_503(self):
        self.gateway.fail = True
        response, body = self.call("GET", "/audit/workos")
        self.assertEqual(response.status, 503)
        self.assertIsNone(response.getheader("Location"))
        self.assertIn(b"audit viewer is unavailable", body)
