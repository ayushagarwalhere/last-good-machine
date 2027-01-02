"""The night's sweater: the knit chart drawn from a receipt, and its public endpoints."""

import gzip
import http.client
import re
import struct
import unittest
import zlib

from lgm import knit
from lgm.server import FEATURED_RECEIPT, SEED_DIR
from tests.test_server_public import SHORT, PublicDesk

GOLD = knit._rgb(knit.YARN["g"][0])


def action(n, kind="write_file", status="complete"):
    return {
        "id": f"action-{n}",
        "number": n,
        "input": {"kind": kind},
        "status": status,
    }


def fixture(applied=True):
    """A controller-journal receipt: 6 actions, action 4 reproduced, 2 bisect labs, a replay, a repair."""
    run = {
        "id": "run-fixture00001",
        "phase": "repaired" if applied else "awaiting_approval",
        "actions": [
            action(1, "execute"),
            action(2, "read_file"),
            action(3, "execute", status="failed"),
            action(4),
            action(5, "read_file"),
            action(6),
        ],
        "investigation": {
            "probes": [
                {"order": 1, "checkpoint": "c1", "role": "bisect", "passed": True},
                {
                    "order": 2,
                    "checkpoint": "c4",
                    "role": "confirm_bad",
                    "passed": False,
                },
                {"order": 3, "checkpoint": "c1", "role": "replay", "passed": False},
            ],
            "transitions": [{"status": "reproduced", "action_id": "action-4"}],
        },
        "proposals": [
            {
                "status": "verified",
                "proposal": {"op": "restore_file"},
                "verification": [{}],
            }
        ],
    }
    if applied:
        run["application"] = {"status": "applied"}
    return run


def pixels(png):
    """Decode our own filter-0 RGB PNG: (width, height, raw scanline bytes without filter bytes)."""
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", png[16:24])
    raw = zlib.decompress(png[png.index(b"IDAT") + 4 : png.index(b"IEND") - 8])
    stride = width * 3 + 1
    assert all(raw[y * stride] == 0 for y in range(height))
    return (
        width,
        height,
        b"".join(raw[y * stride + 1 : (y + 1) * stride] for y in range(height)),
    )


def count(rgb, colour):
    return sum(rgb[i : i + 3] == colour for i in range(0, len(rgb), 3))


class Pattern(unittest.TestCase):
    def test_repaired_night_is_darned_in_gold(self):
        night = knit.pattern(fixture(), "recorded 31 Dec 2026")
        self.assertEqual(night["culprit"], 4)
        self.assertEqual(
            night["labs"], 4
        )  # two bisect checkpoints, the replay, one verification
        self.assertTrue(night["repaired"])
        grid, numbers = knit.chart(night)
        self.assertEqual(sorted(numbers.values()), [1, 2, 3, 4, 5, 6])
        row = next(y for y, n in numbers.items() if n == 4)
        self.assertIn("g", grid[row])
        self.assertNotIn("h", sum(grid, []))
        self.assertEqual(
            {grid[y][0] for y, n in numbers.items() if n != 4}, {".", "p", "d"}
        )
        self.assertIn("DARNED IN GOLD: REPAIRED", knit.lettering(night))
        self.assertIn("RECORDED 31 DEC 2026", knit.lettering(night))
        self.assertIn("url(#k-gold)", knit.svg(night))
        self.assertGreater(count(pixels(knit.png(night))[2], GOLD), 0)

    def test_a_post_hoc_repair_never_renders_the_bare_repaired(self):
        approval = {
            "post_hoc": True,
            "approvals": [
                {"at_ist": "2027-01-01T01:06", "result": "refused"},
                {
                    "at_ist": "2027-01-01T01:32:47+05:30",
                    "result": "approved and applied",
                },
            ],
        }
        cases = [
            (
                dict(fixture(), night={"after_approval": approval}),
                [],
                "approved 1 Jan 2027",
            ),
            (
                fixture(),
                ["repaired post hoc"],
                "approved after the night",
            ),  # no date recorded
        ]
        for run, flags, when in cases:
            night = knit.pattern(run, "recorded 31 Dec 2026", flags)
            self.assertTrue(night["repaired_post_hoc"])
            self.assertEqual(night["flags"], [])
            lines = knit.facts(night)
            self.assertIn("REPAIRED POST HOC", lines)
            self.assertIn(when.upper(), lines)
            self.assertIn("RECORDED 31 DEC 2026", lines)
            for line in lines:
                self.assertNotRegex(line, r"(^|: )REPAIRED$")
            self.assertIn(f"REPAIRED POST HOC · {when}", knit.describe(night))
            self.assertNotIn("DARNED IN GOLD: REPAIRED", knit.svg(night))
            # gold is still knitted: the receipt says the repair was applied
            self.assertGreater(count(pixels(knit.png(night))[2], GOLD), 0)
        # not applied: a post-hoc approval that was never applied is not repaired at all
        run = dict(fixture(applied=False), night={"after_approval": approval})
        night = knit.pattern(run, "recorded 31 Dec 2026")
        self.assertFalse(night["repaired_post_hoc"])
        self.assertIn("NOT REPAIRED: HOLE OPEN", knit.lettering(night))

    def test_not_repaired_night_has_no_gold_and_an_open_hole(self):
        for run in (
            fixture(applied=False),
            dict(fixture(), application={"status": "failed"}),
        ):
            night = knit.pattern(run, "recorded 31 Dec 2026")
            self.assertFalse(night["repaired"])
            cells = sum(knit.chart(night)[0], [])
            self.assertNotIn("g", cells)
            self.assertEqual(cells.count("h"), knit.HOLE)
            self.assertIn("NOT REPAIRED: HOLE OPEN", knit.lettering(night))
            self.assertNotIn("url(#k-gold)", knit.svg(night))
            self.assertIn("left open", knit.describe(night))
            for png in (knit.png(night), knit.card(night)):
                self.assertEqual(count(pixels(png)[2], GOLD), 0)

    def test_applied_without_a_reproduced_culprit_draws_no_darn(self):
        run = dict(fixture(), investigation={"transitions": []}, phase="healthy")
        night = knit.pattern(run, "recorded 31 Dec 2026")
        self.assertIsNone(night["culprit"])
        self.assertFalse(night["repaired"])
        self.assertTrue({"g", "h"}.isdisjoint(sum(knit.chart(night)[0], [])))
        self.assertIn("NOTHING BROKE", knit.lettering(night))

    def test_bench_summary_shape(self):
        run = {
            "run_id": "run-bench0000001",
            "final_phase": "declined",
            "actions": [{"n": 1, "kind": "execute", "status": "complete"}]
            + [{"n": 2, "kind": "write_file", "status": "complete"}],
            "investigation": {"transitions": [{"action": 2, "status": "reproduced"}]},
            "proposals": [{"op": "full_rewind_preview", "status": "rejected"}],
        }
        night = knit.pattern(run, "recorded 31 Dec 2026", ["post hoc"])
        self.assertEqual(
            (night["run_id"], night["culprit"], night["labs"]),
            ("run-bench0000001", 2, 1),
        )
        self.assertEqual(knit.lettering(night)[2], "POST HOC")

    def test_one_thread_per_lab_and_card_size(self):
        night = knit.pattern(fixture(), "sample: not a real night")
        grid, _ = knit.chart(night)
        # each thread starts on the first linen row under the hem
        first = next(row for row in grid if " " in row)
        self.assertEqual(first.count("m"), night["labs"])
        self.assertIn("SAMPLE: NOT A REAL NIGHT", knit.lettering(night))
        width, height, _ = pixels(knit.card(night))
        self.assertEqual((width, height), (1200, 630))

    def test_every_lettering_line_fits_and_uses_known_letters(self):
        night = knit.pattern(
            fixture(applied=False), "sample: not a real night", ["repaired post hoc"]
        )
        for line in knit.facts(night):
            self.assertLessEqual(len(line), knit.MAX_CHARS)
            self.assertTrue(set(line) <= set(knit.FONT), line)


class Endpoints(PublicDesk):
    receipt = FEATURED_RECEIPT
    seed_dir = SEED_DIR

    def get(self, path, headers=None):
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=10
        )
        connection.request(
            "GET", path, headers=dict({"Host": SHORT}, **(headers or {}))
        )
        response = connection.getresponse()
        result = response.status, dict(response.getheaders()), response.read()
        connection.close()
        return result

    def test_featured_night_files(self):
        base = "/api/public/nights/run-918f0c7731cb/"
        code, head, body = self.get(base + "knit.svg", {"Accept-Encoding": "gzip"})
        self.assertEqual(
            (code, head["Content-Type"], head["Content-Encoding"]),
            (200, "image/svg+xml", "gzip"),
        )
        svg = gzip.decompress(body).decode()
        self.assertIn("recorded 31 Dec 2026", svg)
        self.assertIn("darned in gold", svg)
        self.assertIn("default-src 'self'", head["Content-Security-Policy"])
        self.assertNotIn("style=", svg)
        code, head, body = self.get(base + "knit.png")
        self.assertEqual((code, head["Content-Type"]), (200, "image/png"))
        self.assertGreater(count(pixels(body)[2], GOLD), 0)
        code, _, body = self.get(base + "wear.png")
        self.assertEqual((code, pixels(body)[:2]), (200, (1200, 630)))

    def test_share_page_has_open_graph_tags_and_no_inline_style(self):
        code, head, body = self.get("/nights/run-918f0c7731cb")
        page = body.decode()
        self.assertEqual(
            (code, head["Content-Type"]), (200, "text/html; charset=utf-8")
        )
        self.assertIn(
            f'<meta property="og:image" content="https://{SHORT}/api/public/nights/run-918f0c7731cb/wear.png">',
            page,
        )
        self.assertIn('property="og:image:width" content="1200"', page)
        self.assertIn('name="twitter:card" content="summary_large_image"', page)
        self.assertIn('download="run-918f0c7731cb-sweater.png"', page)
        self.assertNotRegex(page, r"\sstyle=|<style|<script")

    def test_committed_nights_are_labelled_recorded_post_hoc_or_void(self):
        cases = {
            "run-9628238fa371": (
                "recorded 31 dec 2026",
                "left open",
            ),  # N3 night 1, declined
            "run-0077fdfab59f": (
                "post hoc",
                "darned in gold",
            ),  # post-hoc N3 isolate night 1
            "run-d6543f5aa2d0": ("voided attempt", "no single action"),
        }
        for run_id, words in cases.items():
            code, _, body = self.get(f"/api/public/nights/{run_id}/knit.svg")
            self.assertEqual(code, 200, run_id)
            svg = body.decode().lower()
            for word in words:
                self.assertIn(word, svg, run_id)
        # Night 9's repair was approved after the round: its sweater says so, with the date.
        night = self.server.sweater("run-918f0c7731cb")
        self.assertTrue(night["repaired"] and night["repaired_post_hoc"])
        self.assertEqual(night["approved"], "1 Jan 2027")
        self.assertEqual(night["provenance"], "recorded 31 Dec 2026")
        self.assertEqual(
            knit.lettering(night)[1:],
            ["RECORDED 31 DEC 2026", "REPAIRED POST HOC", "APPROVED 1 JAN 2027"],
        )

    def test_post_hoc_repair_is_labelled_on_the_chart_card_and_share_page(self):
        words = "REPAIRED POST HOC · approved 1 Jan 2027"
        code, _, body = self.get("/api/public/nights/run-918f0c7731cb/knit.svg")
        self.assertIn(words, body.decode())
        page = self.get("/nights/run-918f0c7731cb")[2].decode()
        self.assertRegex(page, r'property="og:image:alt" content="[^"]*' + words)
        self.assertRegex(page, r'property="og:description" content="[^"]*' + words)
        self.assertNotIn("DARNED IN GOLD: REPAIRED", page + body.decode())

    def test_unknown_or_malformed_run_is_404(self):
        for path in (
            "/api/public/nights/run-ffffffffffff/knit.svg",
            "/api/public/nights/..%2f..%2fetc/knit.png",
            "/api/public/nights/run-918f0c7731cb/knit.gif",
            "/nights/run-ffffffffffff",
            "/nights/<script>",
        ):
            code, _, body = self.get(path)
            self.assertEqual(code, 404, path)
            self.assertNotIn(b"<script>", body)


class SampleNight(PublicDesk):
    def test_the_scripted_sample_is_labelled_sample(self):
        night = self.server.sweater("run-featured0001")
        self.assertEqual(night["provenance"], "sample: not a real night")
        self.assertIn("SAMPLE: NOT A REAL NIGHT", knit.lettering(night))
        # Only the featured run of this desk's own store is public, never its other runs.
        self.app.store.put(
            "run", "run-notpublic01", {"id": "run-notpublic01", "actions": []}
        )
        self.assertIsNone(self.server.sweater("run-notpublic01"))
        self.assertTrue(re.search(r"sample: not a real night", knit.describe(night)))


if __name__ == "__main__":
    unittest.main()
