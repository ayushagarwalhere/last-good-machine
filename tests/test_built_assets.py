"""Every file the built desk asks for is served publicly, with its type.

The desk is a Vite build in lgm/web: a prerendered index.html, hashed bundles in assets/, the
embroidery in art/ and the fonts. A file that the page references but the server's static
allow-list refuses (a 401 or a 404 for a bundle) is a blank or half-styled page, so this walks the
build the way a browser does and fetches every reference through the real handler."""

import gzip
import http.client
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urljoin, urlsplit

from lgm import server as server_module
from tests.test_server_public import SHORT, PublicDesk

WEB = Path(server_module.__file__).parent / "web"
ROOT = WEB.parents[1]
ART_INDEX = ROOT / "web" / "src" / "art" / "index.json"
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
    ".webp": "image/webp",
    ".jpg": "image/jpeg",
}
# The data files the desk script fetches by name (desk.js: loadNights, loadReplay, loadReceipts).
DATA = ("nights.json", "scoreboard.json", "replay.json", "live-receipts.json")


def local(base, ref):
    """The site path a reference resolves to, or None for external, data: and in-page links."""
    if not ref or ref.startswith(("#", "data:", "mailto:")) or "${" in ref:
        return None
    url = urlsplit(urljoin("http://desk" + base, ref))
    return url.path if url.netloc == "desk" else None


def references(root=WEB):
    """Every same-origin file the built page in `root` can load, as {site path: where it was found}."""
    found = {}

    def add(base, ref, where):
        path = local(base, ref)
        if (
            path and Path(path).suffix
        ):  # routes like auth/login and audit/workos are not files
            found.setdefault(path, where)

    html = (root / "index.html").read_text(encoding="utf-8")
    for ref in re.findall(r'\s(?:src|href)="([^"]+)"', html):
        add("/", ref, "index.html")
    for css in root.glob("assets/*.css"):
        for ref in re.findall(
            r"url\(\s*['\"]?([^'\")]+)", css.read_text(encoding="utf-8")
        ):
            add("/assets/" + css.name, ref, css.name)
    for js in root.glob("assets/*.js"):
        text = js.read_text(encoding="utf-8")
        # lazy chunks, imported relative to the bundle
        for ref in re.findall(r"[\"'`](\./[\w-]+\.(?:js|css))[\"'`]", text):
            add("/assets/" + js.name, ref, js.name)
        # art the components load by a fixed name (the page's base is the site root)
        for ref in re.findall(r"[\"'`]((?:art|fonts)/[\w./-]+\.\w+)[\"'`]", text):
            add("/", ref, js.name)
    # the embroidery the <Stitch> components load by id: each mask file and the picture it names
    index = json.loads(ART_INDEX.read_text("utf-8"))
    for art in index:
        add("/", f"art/{art}.json", "art/index.json")
        src = json.loads((root / "art" / f"{art}.json").read_text("utf-8"))["src"]
        add("/", src, f"art/{art}.json")
    # each night card's photo and its embroidered twin
    for night in json.loads((root / "nights.json").read_text("utf-8"))["nights"]:
        for name in (night["run"], night["run"] + "-emb"):
            add("/", f"art/nights/{name}.webp", "nights.json")
    for name in DATA:
        add("/", name, "desk.js")
    return found


class BuiltAssets(PublicDesk):
    def fetch(self, path, accept_encoding="gzip"):
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=10
        )
        connection.request(
            "GET", path, headers={"Host": SHORT, "Accept-Encoding": accept_encoding}
        )
        response = connection.getresponse()
        body = response.read()
        connection.close()
        return response, body

    def test_the_walk_finds_the_whole_build(self):
        found = references()
        # the entry bundle and its stylesheet, a lazy chunk, fonts, art, night photos, data
        for pattern in (
            r"/assets/index-[\w-]+\.js",
            r"/assets/index-[\w-]+\.css",
            r"/assets/desk-[\w-]+\.js",
            r"/fonts/\w+.*\.woff2",
            r"/art/hero-pc\.webp",
            r"/art/linen\.jpg",
            r"/art/nights/run-\w+-emb\.webp",
            r"/nights\.json",
        ):
            self.assertTrue(
                any(re.fullmatch(pattern, p) for p in found), (pattern, sorted(found))
            )
        # and nothing the build emitted is left unreferenced (a stale bundle would be)
        emitted = {"/assets/" + f.name for f in WEB.glob("assets/*")}
        self.assertEqual(emitted - set(found), set())

    def test_every_referenced_file_is_served_with_its_type(self):
        for path, where in sorted(references().items()):
            with self.subTest(path=path, referenced_in=where):
                self.assertIn(Path(path).suffix, TYPES, "no MIME type for this file")
                response, body = self.fetch(path)
                self.assertEqual(response.status, 200, body[:200])
                self.assertEqual(
                    response.getheader("Content-Type"), TYPES[Path(path).suffix]
                )
                self.assertEqual(
                    response.getheader("X-Content-Type-Options"), "nosniff"
                )
                if response.getheader("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                self.assertEqual(body, (WEB / path.lstrip("/")).read_bytes())

    def test_hashed_bundles_are_cached_and_nothing_else_is(self):
        for path in references():
            with self.subTest(path=path):
                response, _ = self.fetch(path)
                expected = (
                    server_module.IMMUTABLE
                    if path.startswith("/assets/")
                    else "no-store"
                )
                self.assertEqual(response.getheader("Cache-Control"), expected)
        response, _ = self.fetch("/")
        self.assertEqual(response.getheader("Cache-Control"), "no-store")

    def test_the_page_keeps_the_strict_policy(self):
        response, body = self.fetch("/", "identity")
        policy = response.getheader("Content-Security-Policy")
        for rule in (
            "default-src 'self'",
            "script-src 'self'",
            "style-src 'self'",
            "object-src 'none'",
            "frame-ancestors 'none'",
        ):
            self.assertIn(rule, policy)
        self.assertNotIn("unsafe-inline", policy)
        self.assertNotIn("unsafe-eval", policy)
        # the prerendered page needs neither: no inline script or style
        html = body.decode("utf-8")
        self.assertNotRegex(html, r"<script(?![^>]*\ssrc=)[^>]*>")
        self.assertNotRegex(html, r"\sstyle=\"")
        self.assertNotIn("<style", html)

    def test_head_answers_like_get_without_a_body(self):
        for path in (
            "/",
            "/api/public",
            next(p for p in references() if p.endswith(".css")),
        ):
            get, body = self.fetch(path, "identity")
            connection = http.client.HTTPConnection(
                "127.0.0.1", self.server.server_port, timeout=10
            )
            try:
                connection.request(
                    "HEAD", path, headers={"Host": SHORT, "Accept-Encoding": "identity"}
                )
                head = connection.getresponse()
                self.assertEqual(head.status, get.status, path)
                self.assertEqual(
                    head.getheader("Content-Type"), get.getheader("Content-Type"), path
                )
                self.assertEqual(head.getheader("Content-Length"), str(len(body)), path)
                self.assertEqual(head.read(), b"", path)
            finally:
                connection.close()

    def test_stylesheets_reach_the_art_relatively(self):
        # the replay site serves the build under a sub-path, where /art/… would miss
        for path in (p for p in references() if p.endswith(".css")):
            css = (WEB / path.lstrip("/")).read_text(encoding="utf-8")
            self.assertNotRegex(css, r"url\(\s*['\"]?/", path)

    def test_gzip_is_computed_once_per_file_version(self):
        server_module.gzipped.cache_clear()
        path = next(p for p in references() if p.endswith(".js"))
        for _ in range(3):
            self.fetch(path)
        info = server_module.gzipped.cache_info()
        self.assertEqual((info.misses, info.hits), (1, 2))

    def test_a_page_load_burst_is_served_in_full(self):
        # a first visit opens every bundle, font and picture at once; none may be refused
        paths = sorted(references())[:60]
        with ThreadPoolExecutor(len(paths)) as pool:
            codes = list(pool.map(lambda p: self.fetch(p)[0].status, paths))
        self.assertEqual(codes, [200] * len(paths))
        # the burst only passes by timing on a quiet machine; the listen backlog is what makes it hold
        self.assertGreaterEqual(server_module.IncidentServer.request_queue_size, 64)

    def test_a_public_route_this_desk_lacks_is_404_never_401(self):
        # the Box card (docs/box-card.md) hides on 404; a 401 would read as "sign in"
        for path in ("/api/public/box-missing", "/api/public/nope", "/api/public/x/y"):
            with self.subTest(path=path):
                response, body = self.fetch(path)
                self.assertEqual(response.status, 404)
                self.assertEqual(json.loads(body), {"error": "Not found"})
        # the operator API still asks for the token
        response, _ = self.fetch("/api/state")
        self.assertEqual(response.status, 401)


@unittest.skipUnless(shutil.which("sh"), "needs a POSIX sh")
class ReplaySite(unittest.TestCase):
    def test_the_replay_copy_holds_every_file_its_page_loads(self):
        with tempfile.TemporaryDirectory() as out:
            subprocess.run(
                ["sh", str(ROOT / "scripts" / "build_replay_site.sh"), out],
                check=True,
                capture_output=True,
            )
            site = Path(out)
            self.assertTrue(
                (site / ".nojekyll").is_file()
            )  # GitHub Pages serves assets/ as is
            found = references(site)
            self.assertEqual(found.keys(), references().keys())
            for path in found:
                with self.subTest(path=path):
                    copy = site / path.lstrip("/")
                    self.assertTrue(copy.is_file())
                    self.assertEqual(
                        copy.read_bytes(), (WEB / path.lstrip("/")).read_bytes()
                    )


class DroppedConnections(unittest.TestCase):
    def test_a_browser_leaving_mid_download_is_not_logged_as_an_error(self):
        server = server_module.IncidentServer.__new__(server_module.IncidentServer)
        with patch("socketserver.BaseServer.handle_error") as reported:
            for dropped in (
                ConnectionAbortedError(),
                ConnectionResetError(),
                BrokenPipeError(),
            ):
                try:
                    raise dropped
                except ConnectionError:
                    server.handle_error(None, ("127.0.0.1", 1))
            reported.assert_not_called()
            try:
                raise ValueError("a real fault")
            except ValueError:
                server.handle_error(None, ("127.0.0.1", 1))
            reported.assert_called_once()


if __name__ == "__main__":
    unittest.main()
