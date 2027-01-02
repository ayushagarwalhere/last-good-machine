"""Judge path (fake WorkOS): try to approve, get refused server-side, see the refusal in the
public redacted audit trail; plus the read-only MCP endpoint."""

import json
import unittest
import urllib.parse

import tests.test_workos as tw
from lgm import public_views


class JudgePath(unittest.TestCase):
    owner, extra = tw.OWNER, {"LGM_REPAIR_APPROVAL": "stepup"}
    setUp, tearDown, call = (
        tw.OwnerSignIn.setUp,
        tw.OwnerSignIn.tearDown,
        tw.OwnerSignIn.call,
    )
    pending = tw.StepUp.pending

    def audit(self):
        r, body = self.call("GET", "/api/public/audit")
        self.assertEqual(r.status, 200, body)
        return json.loads(body), body

    def try_approve(self, url):
        r, body = self.call("GET", url)
        self.assertEqual(r.status, 302, body)
        query = dict(
            urllib.parse.parse_qsl(urllib.parse.urlsplit(r.getheader("Location")).query)
        )
        return self.call(
            "GET",
            "/auth/callback?"
            + urllib.parse.urlencode({"code": "c", "state": query["state"]}),
        )

    def test_non_admin_is_refused_and_sees_it_in_the_trail(self):
        self.server.approver_role, self.gateway.role = "admin", "member"
        self.gateway.user = {
            "id": "user_judge01",
            "first_name": "Judge",
            "email": "judge@example.com",
        }
        run = self.pending()
        view, _ = self.audit()
        [waiting] = view["pending"]
        self.assertEqual(waiting["run_id"], run["id"])
        r, body = self.try_approve(waiting["approve_url"])
        self.assertEqual(r.status, 403, body)
        self.assertIn(b"Nothing was changed", body)
        self.assertEqual(
            self.app.store.get("run", run["id"])["phase"], "awaiting_approval"
        )
        view, raw = self.audit()
        refused = [row for row in view["trail"] if row["source"] == "live journal"]
        self.assertEqual(len(refused), 1, view)
        self.assertEqual(
            {k: refused[0][k] for k in ("decision", "actor_type", "role", "run_id")},
            {
                "decision": "refused",
                "actor_type": "user",
                "role": "member",
                "run_id": run["id"],
            },
        )
        self.assertTrue(refused[0]["time_ist"].endswith(" IST"))
        for private in (b"judge@example.com", b"user_judge01", b"Judge", b"bearer-1"):
            self.assertNotIn(private, raw)

    def test_recorded_owner_approval_is_shown(self):
        view, raw = self.audit()
        [row] = [r for r in view["trail"] if r["source"].startswith("recorded")]
        self.assertEqual(
            (row["decision"], row["actor_type"], row["role"], row["run_id"]),
            ("approved", "user", "admin", "run-918f0c7731cb"),
        )
        self.assertEqual(row["time_ist"], "2027-01-01 01:32:47 IST")
        self.assertEqual(row["proposal_sha256"], "89ee6324d09f0ad8")
        self.assertIn("round 6 night 9", row["source"])
        self.assertNotIn(b"Daksh", raw)

    def test_owner_approval_and_agent_decline_rows(self):
        run, other = self.pending(), self.pending()
        r, body = self.try_approve("/auth/login?approve=" + run["id"])
        self.assertEqual(r.status, 200, body)
        tw.StepUp.wait_applied(self, run["id"])
        self.app.controller.decline(other["id"], "test decline")
        rows = {
            row["run_id"]: row
            for row in self.audit()[0]["trail"]
            if row["source"] == "live journal"
        }
        self.assertEqual(
            (rows[run["id"]]["decision"], rows[run["id"]]["actor_type"]),
            ("approved", "user"),
        )
        self.assertEqual(
            (rows[other["id"]]["decision"], rows[other["id"]]["actor_type"]),
            ("declined", "agent"),
        )

    def test_no_pending_list_without_sign_in(self):
        self.app.workos.client_id = None
        self.pending()
        self.assertEqual(self.audit()[0]["pending"], [])


class ReadOnlyMCP(unittest.TestCase):
    owner, extra = tw.OWNER, {}
    setUp, tearDown, call = (
        tw.OwnerSignIn.setUp,
        tw.OwnerSignIn.tearDown,
        tw.OwnerSignIn.call,
    )

    def rpc(self, method, params=None, key=1):
        message = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if key is not None:
            message["id"] = key
        r, body = self.call(
            "POST", "/mcp", message, {"Content-Type": "application/json"}
        )
        return r, json.loads(body) if body else None

    def tool(self, name, **arguments):
        r, reply = self.rpc("tools/call", {"name": name, "arguments": arguments})
        self.assertEqual(r.status, 200)
        return reply["result"]

    def test_handshake_and_tools(self):
        _, reply = self.rpc("initialize", {"protocolVersion": "2025-06-18"})
        self.assertEqual(reply["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("tools", reply["result"]["capabilities"])
        r, reply = self.rpc("notifications/initialized", key=None)
        self.assertEqual((r.status, reply), (202, None))
        names = {t["name"] for t in self.rpc("tools/list")[1]["result"]["tools"]}
        self.assertEqual(names, {"list_nights", "get_night", "get_receipt", "health"})

    def test_nights_and_receipts(self):
        nights = self.tool("list_nights")["structuredContent"]["result"]
        ids = {n["id"] for n in nights}
        self.assertIn("round6/night9-after-approval", ids)
        self.assertIn("raw/boot-builtin-1", ids)
        self.assertFalse(any("journals" in i or "calls" in i for i in ids))
        # every row has a verdict in words, and only raw/ receipts call themselves the pre-registered 25
        self.assertTrue(all(n["verdict"] for n in nights))
        by_id = {n["id"]: n for n in nights}
        self.assertEqual(
            by_id["round9/run-7454620402d8"]["verdict"],
            "no verdict recorded (task failed)",
        )
        self.assertEqual(by_id["round9/run-7454620402d8"]["round"], "9")
        self.assertEqual(
            by_id["memory-v5/receipt-run-8dbfcd775f7f"]["round"], "memory-v5"
        )
        self.assertEqual(by_id["raw/boot-builtin-1"]["round"], "pre-registered 25")
        night = self.tool("get_night", id="round6/night9-after-approval")
        summary = night["structuredContent"]["result"]
        self.assertEqual(
            (summary["final_phase"], summary["post_hoc"]), ("repaired", True)
        )
        full = self.tool("get_receipt", id="round6/boot-builtin-9")
        self.assertEqual(
            full["structuredContent"]["result"]["run_id"], "run-918f0c7731cb"
        )
        bad = self.tool("get_receipt", id="../../lgm/server")
        self.assertTrue(bad["isError"])
        health = self.tool("health")["structuredContent"]["result"]
        self.assertIn("connectors", health)

    def test_operator_actions_are_not_tools(self):
        for name in ("apply", "decline", "drill"):
            self.assertTrue(self.tool(name)["isError"])
        _, reply = self.rpc("resources/list")
        self.assertEqual(reply["error"]["code"], -32601)

    def test_bad_requests(self):
        r, body = self.call("POST", "/mcp", None)
        self.assertEqual(json.loads(body)["error"]["code"], -32600)
        self.assertEqual(self.call("GET", "/mcp")[0].status, 405)
        r, _ = self.call(
            "POST",
            "/mcp",
            {"jsonrpc": "2.0", "id": 1, "method": "ping"},
            {"Origin": "https://evil.example"},
        )
        self.assertEqual(r.status, 403)

    def test_redacted_like_the_desk(self):
        secret = "sekrit-value-123"
        self.server.secret_values = (secret,)
        original = public_views.mcp_call
        public_views.mcp_call = lambda *_: {"token": "x", "note": "a " + secret}
        try:
            value = self.tool("health")["structuredContent"]["result"]
        finally:
            public_views.mcp_call = original
        self.assertEqual(value, {"note": "a [redacted]"})


if __name__ == "__main__":
    unittest.main()
