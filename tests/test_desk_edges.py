"""Edges of the public desk and the guard: rate limiter, X-Forwarded-For, health route,
static-file traversal, WER, the Box folder-switch truth table and the Pinecone fallback."""

import gzip
import http.client
import json
import random
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from lgm import server as server_module
from lgm.common import LGMError
from lgm.guards import assess
from lgm.integrations import (
    SWITCH_OFF,
    SWITCH_ON,
    ConnectorError,
    PineconeMemory,
    Retrieval,
    switch_name,
    wer,
    words,
)
from lgm.memory import MemoryManager
from lgm.server import Handler, IncidentServer, Limiter
from lgm.store import Store
from tests.test_box_governance import published
from tests.test_server_public import LONG, SHORT, TOKEN, PublicDesk
from tests.test_services import record


class LimiterProperties(unittest.TestCase):
    LIMITS = {"ask": [("all", 7, 50), ("client", 3, 20)]}

    def model(self, events):
        """Reference sliding windows: a call passes iff every bucket has room; refusals cost nothing."""
        kept, out = [], []
        for at, client in events:
            ok = all(
                sum(
                    1
                    for t, c in kept
                    if t > at - window and (scope == "all" or c == client)
                )
                < limit
                for scope, limit, window in self.LIMITS["ask"]
            )
            if ok:
                kept.append((at, client))
            out.append(ok)
        return out

    def test_matches_a_reference_model_on_random_traffic(self):
        for seed in range(60):
            with self.subTest(seed=seed):
                rng = random.Random(seed)
                at, events = 0.0, []
                for _ in range(120):
                    at += rng.choice([0, 0.5, 1, 3, 7, 20, 51])
                    events.append((at, rng.choice("abcd")))
                limiter = Limiter()
                with patch.dict(server_module.LIMITS, self.LIMITS):
                    self.assertEqual(
                        [limiter.allow("ask", c, at=t) for t, c in events],
                        self.model(events),
                    )

    def test_window_edge_is_exclusive(self):
        limiter = Limiter()
        with patch.dict(server_module.LIMITS, {"ask": [("client", 1, 10)]}):
            self.assertTrue(limiter.allow("ask", "a", at=100))
            self.assertFalse(limiter.allow("ask", "a", at=109.999))
            self.assertTrue(
                limiter.allow("ask", "a", at=110)
            )  # the old hit is exactly one window old

    def test_refused_call_consumes_no_bucket(self):
        limiter = Limiter()
        with patch.dict(
            server_module.LIMITS, {"ask": [("all", 2, 60), ("client", 1, 60)]}
        ):
            self.assertTrue(limiter.allow("ask", "a", at=0))
            for t in range(1, 10):
                self.assertFalse(
                    limiter.allow("ask", "a", at=t)
                )  # client full: must not eat the global slot
            self.assertTrue(limiter.allow("ask", "b", at=10))
            self.assertEqual(limiter.left("ask", at=11), 0)

    def test_operations_have_separate_windows(self):
        limiter = Limiter()
        with patch.dict(
            server_module.LIMITS, {"ask": [("all", 1, 60)], "search": [("all", 1, 60)]}
        ):
            self.assertTrue(limiter.allow("ask", "a", at=0))
            self.assertTrue(limiter.allow("search", "a", at=0))
            self.assertFalse(limiter.allow("ask", "a", at=1))

    def test_left_reports_the_tightest_global_window(self):
        limiter = Limiter()
        with patch.dict(
            server_module.LIMITS, {"drill": [("all", 6, 3600), ("all", 40, 86400)]}
        ):
            for t in range(5):
                limiter.allow("drill", "x", at=t)
            self.assertEqual(limiter.left("drill", at=10), 1)
            self.assertEqual(
                limiter.left("drill", at=3605), 6
            )  # hour window slid, day window still has room

    def test_every_public_operation_has_a_global_cap(self):
        for operation in server_module.PUBLIC_OPERATIONS:
            with self.subTest(operation=operation):
                self.assertTrue(
                    any(
                        scope == "all"
                        for scope, _, _ in server_module.LIMITS[operation]
                    )
                )


def handler(forwarded=None, peer="10.0.0.9", local=False):
    headers = {} if forwarded is None else {"X-Forwarded-For": forwarded}
    return SimpleNamespace(
        server=SimpleNamespace(local=local, headers_logged=True),
        headers=SimpleNamespace(
            get=lambda k, d="": headers.get(k, d), keys=headers.keys
        ),
        client_address=(peer, 5555),
    )


class ForwardedFor(unittest.TestCase):
    def test_client_is_the_rightmost_entry_the_proxy_appended(self):
        cases = [
            (None, "10.0.0.9"),
            ("", "10.0.0.9"),
            ("203.0.113.5", "203.0.113.5"),
            (
                "1.1.1.1, 203.0.113.5",
                "203.0.113.5",
            ),  # a visitor-sent first entry is ignored
            ("evil, also-evil,203.0.113.5", "203.0.113.5"),
            (
                "203.0.113.5, ",
                "10.0.0.9",
            ),  # blank last entry falls back to the TCP peer
            (" , ", "10.0.0.9"),
        ]
        for forwarded, expected in cases:
            with self.subTest(forwarded=forwarded):
                self.assertEqual(Handler.client(handler(forwarded)), expected)

    def test_loopback_server_ignores_the_header(self):
        self.assertEqual(Handler.client(handler("203.0.113.5", local=True)), "10.0.0.9")


class ForwardedForHttp(PublicDesk):
    def ask(self, forwarded):
        return self.request(
            "POST",
            "/api/public/ask",
            {"question": "what broke?"},
            headers={"X-Forwarded-For": forwarded},
        )[0]

    def test_spoofed_first_entries_do_not_buy_more_calls(self):
        with patch.dict(server_module.LIMITS, {"ask": [("client", 1, 3600)]}):
            self.assertEqual(self.ask("1.1.1.1, 203.0.113.5"), 200)
            self.assertEqual(self.ask("2.2.2.2, 203.0.113.5"), 429)
            self.assertEqual(
                self.ask("203.0.113.6"), 200
            )  # a different real client has its own window


class HealthRoute(PublicDesk):
    def health(self, host=SHORT):
        code, body = self.request("GET", "/api/public/health", host=host)
        return code, json.loads(body)

    def test_needs_no_token_and_lists_every_connector(self):
        code, body = self.health()
        self.assertEqual(code, 200)
        self.assertEqual(
            set(body["connectors"]), {"box", "pinecone", "deepgram", "claude"}
        )
        self.assertTrue(all(c["ok"] is None for c in body["connectors"].values()))
        self.assertIn("features", body)
        self.assertIn("drill_enabled", body)

    def test_failure_detail_is_redacted_and_survives_a_restart(self):
        self.server.mark(
            "pinecone",
            False,
            f"denied {TOKEN} at {self.app.root}/secret and C:\\Users\\x\\y",
        )
        self.server.mark("deepgram", True)
        code, body = self.health()
        pinecone = body["connectors"]["pinecone"]
        self.assertFalse(pinecone["ok"])
        self.assertIn("last_error", pinecone)
        self.assertTrue(body["connectors"]["deepgram"]["ok"])
        text = json.dumps(body)
        self.assertNotIn(TOKEN, text)
        self.assertNotIn(str(self.app.root), text)
        self.assertNotIn("Users", text)
        again = IncidentServer(
            ("127.0.0.1", 0), self.app, TOKEN, "https://" + SHORT, [LONG]
        )
        try:
            self.assertFalse(again.health_summary()["connectors"]["pinecone"]["ok"])
        finally:
            again.server_close()

    def test_corrupt_health_file_starts_empty(self):
        (self.app.root / "public-health.json").write_text("{not json", encoding="utf-8")
        again = IncidentServer(
            ("127.0.0.1", 0), self.app, TOKEN, "https://" + SHORT, [LONG]
        )
        try:
            self.assertIsNone(again.health_summary()["connectors"]["box"]["ok"])
        finally:
            again.server_close()

    def test_unknown_host_is_refused(self):
        self.assertEqual(
            self.request("GET", "/api/public/health", host="evil.example")[0], 403
        )

    def test_pinecone_outage_shows_as_fallback_search_and_unhealthy(self):
        self.app.semantic = Mock(search=Mock(side_effect=ConnectorError("down", 503)))
        self.app.retrieval = Retrieval(self.app.authority, self.app.semantic)
        code, body = self.request(
            "POST", "/api/public/search", {"query": "helper deleted"}
        )
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["mode"], "keyword-fallback")
        pinecone = self.health()[1]["connectors"]["pinecone"]
        self.assertFalse(pinecone["ok"])
        self.assertIn("keyword fallback", pinecone["detail"])


WEB = Path(server_module.__file__).parent / "web"
# the built bundles carry content hashes in their names: find the entry ones
BUNDLE_JS = (
    next(p for p in sorted(WEB.glob("assets/index-*.js"))).relative_to(WEB).as_posix()
)
BUNDLE_CSS = (
    next(p for p in sorted(WEB.glob("assets/index-*.css"))).relative_to(WEB).as_posix()
)
NIGHT_RUN = "run-918f0c7731cb"


class StaticFiles(PublicDesk):
    def test_known_files_are_served_with_their_types(self):
        for path, mime in (
            ("/replay.json", "application/json"),
            ("/fonts/InstrumentSans-OFL.txt", "text/plain; charset=utf-8"),
            ("/fonts/InstrumentSans.woff2", "font/woff2"),
            ("/fonts/ZillaSlab-Bold.woff2", "font/woff2"),
            ("/nights.json", "application/json"),
            ("/scoreboard.json", "application/json"),
            ("/plain.css", "text/css; charset=utf-8"),
            ("/art/hero-pc.webp", "image/webp"),
            ("/art/hero-pc.json", "application/json"),
            ("/art/linen.jpg", "image/jpeg"),
            (f"/art/nights/{NIGHT_RUN}-emb.webp", "image/webp"),
            (f"/{BUNDLE_JS}", "text/javascript; charset=utf-8"),
            (f"/{BUNDLE_CSS}", "text/css; charset=utf-8"),
            ("/", "text/html; charset=utf-8"),
        ):
            with self.subTest(path=path):
                connection = http.client.HTTPConnection(
                    "127.0.0.1", self.server.server_port, timeout=10
                )
                connection.request("GET", path, headers={"Host": SHORT})
                response = connection.getresponse()
                response.read()
                connection.close()
                self.assertEqual(
                    (response.status, response.getheader("Content-Type")), (200, mime)
                )
                self.assertEqual(
                    response.getheader("X-Content-Type-Options"), "nosniff"
                )

    def test_traversal_and_odd_names_never_serve_a_file(self):
        secret = (
            Path(server_module.__file__).parents[1] / "pyproject.toml"
        ).read_bytes()[:40]
        for path in (
            "/../pyproject.toml",
            "/..%2Fpyproject.toml",
            "/%2e%2e/%2e%2e/pyproject.toml",
            "/fonts/../../pyproject.toml",
            "/fonts/../replay.json",
            "/fonts/sub/x.ttf",
            "/assets/../server.py.txt",
            "/assets/sub/x.js",
            "/art/../replay.json",
            "/art/nights/../../replay.json",
            "/art/nights/sub/x.webp",
            "/app.js",
            "/style.css",
            "/../server.js",
            "/.replay.json",
            "/-replay.json",
            "/replay.json/",
            "/server.py",
            "/index.html",
            "/fonts/..\\..\\server.py.txt",
            "//etc/passwd.txt",
            "/C:/Windows/win.ini.txt",
            "/missing.json",
        ):
            with self.subTest(path=path):
                code, body = self.request("GET", path)
                self.assertNotEqual(code, 200)
                self.assertNotIn(secret, body)

    def get(self, path, accept_encoding=None):
        headers = {"Host": SHORT}
        if accept_encoding is not None:
            headers["Accept-Encoding"] = accept_encoding
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=10
        )
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        body = response.read()
        connection.close()
        return response, body

    def test_text_files_are_gzipped_only_when_the_browser_accepts_it(self):
        web = Path(server_module.__file__).parent / "web"
        for path, file in (
            (f"/{BUNDLE_JS}", BUNDLE_JS),
            ("/", "index.html"),
            (f"/{BUNDLE_CSS}", BUNDLE_CSS),
            ("/nights.json", "nights.json"),
        ):
            with self.subTest(path=path):
                response, body = self.get(path, "gzip, deflate, br")
                self.assertEqual(response.getheader("Content-Encoding"), "gzip")
                self.assertEqual(response.getheader("Vary"), "Accept-Encoding")
                self.assertEqual(gzip.decompress(body), (web / file).read_bytes())
                for refused in (None, "identity", "br", "gzip;q=0"):
                    response, body = self.get(path, refused)
                    self.assertIsNone(response.getheader("Content-Encoding"))
                    self.assertEqual(body, (web / file).read_bytes())

    def test_fonts_are_never_gzipped(self):
        response, _ = self.get("/fonts/InstrumentSans.woff2", "gzip")
        self.assertEqual(response.status, 200)
        self.assertIsNone(response.getheader("Content-Encoding"))

    def test_accept_encoding_parsing(self):
        for header, expected in (
            ("gzip", True),
            ("deflate, GZIP;q=0.5", True),
            ("*", True),
            ("gzip;q=0", False),
            ("gzip;q=0.0", False),
            ("gzip;q=oops", False),
            ("br, deflate", False),
            ("", False),
            (None, False),
        ):
            with self.subTest(header=header):
                self.assertIs(server_module.accepts_gzip(header), expected)


class WordErrorRate(unittest.TestCase):
    VOCAB = [
        "restore",
        "the",
        "lgm-report",
        "helper",
        "file",
        "now",
        "why",
        "did",
        "it",
        "break",
    ]

    def sentence(self, rng, n):
        return " ".join(rng.choice(self.VOCAB) for _ in range(n))

    def distance(self, a, b):
        return wer(a, b) * max(len(words(a)), 1)

    def test_metric_properties(self):
        rng = random.Random(959)
        for _ in range(300):
            a, b, c = (self.sentence(rng, rng.randint(0, 8)) for _ in range(3))
            with self.subTest(a=a, b=b, c=c):
                self.assertEqual(wer(a, a), 0)
                self.assertAlmostEqual(
                    self.distance(a, b), self.distance(b, a)
                )  # edit distance is symmetric
                self.assertLessEqual(
                    self.distance(a, c),
                    self.distance(a, b) + self.distance(b, c) + 1e-9,
                )
                self.assertLessEqual(
                    self.distance(a, b), max(len(words(a)), len(words(b)))
                )
                self.assertGreaterEqual(
                    self.distance(a, b), abs(len(words(a)) - len(words(b)))
                )

    def test_case_and_punctuation_are_ignored_but_hyphens_are_not(self):
        self.assertEqual(wer("Restore THE helper.", "restore, the helper!"), 0)
        self.assertEqual(wer("don\u2019t restore", "don't restore"), 0)
        self.assertEqual(
            wer("lgm-report", "lgm report"), 2
        )  # 1 substitution + 1 insertion over 1 word

    def test_insertions_can_push_wer_past_one(self):
        self.assertEqual(wer("helper", "the helper file now"), 3)
        self.assertEqual(
            wer("", "anything at all"), 3
        )  # empty reference divides by 1, not 0


ACTIONS = {
    "exact": {"kind": "delete_file", "path": ".local/bin/helper"},
    "parent": {"kind": "delete_file", "path": ".local/bin"},
    "unrelated": {"kind": "write_file", "path": "project-a/app.py", "content": "x"},
    "read": {"kind": "read_file", "path": ".local/bin/helper"},
}


class BoxGuardTruthTable(unittest.TestCase):
    """Folder switch x record x Box reachability x action -> decision. Unknown state fails closed."""

    def decide(self, switch, disabled, outage, action):
        gateway, box = published()
        name = switch_name("incident-sample")
        on, off = (gateway.folder(n)["id"] for n in (SWITCH_ON, SWITCH_OFF))
        if switch == "off":
            gateway.drag(name, SWITCH_ON, SWITCH_OFF)
        elif switch == "deleted":
            gateway.take(name, on)
        elif switch == "both":
            gateway.items[off].append({"id": "901", "name": name, "type": "file"})
        if disabled:
            box.disable("incident-sample")
        with tempfile.TemporaryDirectory() as directory:
            memory = MemoryManager(Store(Path(directory)), box)
            state = memory.refresh()
            if outage:
                gateway.down = True
                state = memory.refresh()
            return assess(
                ACTIONS[action], state["guards"], not state.get("stale", True)
            )["decision"]

    def expected(self, switch, disabled, outage, action):
        if outage and action != "read":
            return "review"
        if switch == "on" and not disabled and action in {"exact", "parent"}:
            return "block"
        return "allow"

    def table(self, switch):
        for disabled in (False, True):
            for outage in (False, True):
                for action in ACTIONS:
                    with self.subTest(disabled=disabled, outage=outage, action=action):
                        self.assertEqual(
                            self.decide(switch, disabled, outage, action),
                            self.expected(switch, disabled, outage, action),
                        )

    def test_switch_in_guard_on(self):
        self.table("on")

    def test_switch_dragged_to_guard_off(self):
        self.table("off")

    def test_switch_deleted(self):
        self.table("deleted")

    def test_switch_in_both_folders(self):
        self.table("both")

    def test_first_refresh_failing_is_review_not_allow(self):
        gateway, box = published()
        gateway.down = True
        with tempfile.TemporaryDirectory() as directory:
            state = MemoryManager(Store(Path(directory)), box).refresh()
        self.assertTrue(state["stale"])
        self.assertEqual(
            assess(ACTIONS["unrelated"], state["guards"], not state["stale"])[
                "decision"
            ],
            "review",
        )


def authority(*records):
    by_id = {r["id"]: r for r in records}

    def get(key):
        if key not in by_id:
            raise LGMError("Authoritative incident is missing")
        return by_id[key]

    return Mock(list=Mock(return_value=list(records)), get=Mock(side_effect=get))


def other(**changes):
    value = record()
    value.update(id="incident-other", summary="Config key renamed broke invoices")
    value["guard"] = dict(
        value["guard"], incident_id="incident-other", resource="project-a/config.json"
    )
    value.update(changes)
    return value


class PineconeFallback(unittest.TestCase):
    def test_connector_error_falls_back_to_keyword_search(self):
        semantic = Mock(search=Mock(side_effect=ConnectorError("down", 503)))
        result = Retrieval(authority(record()), semantic).search(
            "missing executable report"
        )
        self.assertEqual(
            (result["mode"], result["provider"]), ("keyword-fallback", "keyword")
        )
        self.assertEqual(result["note"], "Pinecone unavailable, keyword fallback")
        self.assertEqual([r["id"] for r in result["results"]], ["incident-sample"])

    def test_malformed_pinecone_answer_falls_back(self):
        for answer in ({}, {"result": {}}, {"result": {"hits": [{"_id": "x"}]}}):
            with self.subTest(answer=answer):
                memory = PineconeMemory(
                    Mock(json=Mock(return_value=answer)), "conn", "lgm-incidents"
                )
                result = Retrieval(authority(record()), memory).search(
                    "missing executable"
                )
                self.assertEqual(result["mode"], "keyword-fallback")

    def test_both_down_is_an_error_not_an_empty_answer(self):
        semantic = Mock(search=Mock(side_effect=ConnectorError("down", 503)))
        box = Mock(list=Mock(side_effect=ConnectorError("box down", 502)))
        with self.assertRaises(ConnectorError):
            Retrieval(box, semantic).search("anything")
        with self.assertRaises(ConnectorError):
            Retrieval(box).search("anything")

    def test_semantic_hits_are_cut_at_the_threshold_inclusive(self):
        semantic = Mock(
            search=Mock(
                return_value=[
                    {"id": "incident-sample", "score": 0.25},
                    {"id": "incident-other", "score": 0.2499},
                ]
            )
        )
        result = Retrieval(
            authority(record(), other()), semantic, min_score=0.25
        ).search("q")
        self.assertEqual([r["id"] for r in result["results"]], ["incident-sample"])
        self.assertEqual(result["mode"], "pinecone")

    def test_stale_index_hits_are_rechecked_against_the_authority(self):
        disabled = other()
        disabled["guard"] = dict(disabled["guard"], status="disabled")
        semantic = Mock(
            search=Mock(
                return_value=[
                    {
                        "id": "incident-gone",
                        "score": 0.9,
                    },  # deleted from Box, still in the index
                    {"id": "incident-other", "score": 0.8},  # guard switched off
                    {"id": "incident-sample", "score": 0.7},
                ]
            )
        )
        result = Retrieval(authority(record(), disabled), semantic).search("q")
        self.assertEqual([r["id"] for r in result["results"]], ["incident-sample"])
        self.assertTrue(
            all(
                r["authoritative"] and not r["authorizes_repair"]
                for r in result["results"]
            )
        )

    def test_environment_filter_and_no_match(self):
        semantic = Mock(
            search=Mock(return_value=[{"id": "incident-sample", "score": 0.9}])
        )
        retrieval = Retrieval(authority(record()), semantic)
        self.assertFalse(retrieval.search("q", "local-simulation")["no_match"])
        self.assertTrue(retrieval.search("q", "sprites-experimental")["no_match"])

    def test_keyword_search_ranks_by_overlap_then_id(self):
        result = Retrieval(authority(other(), record())).search(
            "broke the report helper"
        )
        self.assertEqual(
            [r["id"] for r in result["results"]], ["incident-sample", "incident-other"]
        )
        self.assertEqual(result["mode"], "keyword")


if __name__ == "__main__":
    unittest.main()
