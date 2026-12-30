"""Pat-down: CLI with a fake exec, cached file, public route that never searches live."""

import json
import re
import sys
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).parent))

from test_server_public import PublicDesk

from lgm.__main__ import pat_down
from lgm.sprites import PlatformError

PROBE = Path(__file__).resolve().parents[1] / "lgm" / "probes" / "patdown.py"


def fake_api(found):
    api = Mock()
    api.exec_python.side_effect = lambda name, code, **kw: found(name)
    return api


def clean(name):
    return {
        "files_scanned": 120,
        "env_vars_scanned": 30,
        "truncated": False,
        "counts": {"sk_": 0, "AKIA": 0},
    }


def test_pat_down_records_counts_only(tmp_path):
    out = tmp_path / "patdown.json"
    report = pat_down(fake_api(clean), ["lgm", "bench", "lab"], out)
    assert [s["name"] for s in report["sprites"]] == ["lgm", "bench", "lab"]
    assert all(
        s["hits"] == 0 and s["checked"] and s["files_scanned"] == 120
        for s in report["sprites"]
    )
    assert json.loads(out.read_text()) == report
    assert report["checked_at"]


def test_pat_down_sends_the_probe_and_counts_hits(tmp_path):
    api = fake_api(lambda n: {"files_scanned": 3, "counts": {"ghp_": 2, "AKIA": 1}})
    report = pat_down(api, ["lgm"], tmp_path / "p.json")
    assert report["sprites"][0]["hits"] == 3
    assert api.exec_python.call_args.args[1] == PROBE.read_text(encoding="utf-8")


def test_unreachable_sprite_is_never_reported_clean(tmp_path):
    def found(name):
        if name == "bench":
            raise PlatformError("probe_command_failed")
        return clean(name)

    report = pat_down(fake_api(found), ["lgm", "bench"], tmp_path / "p.json")
    bench = report["sprites"][1]
    assert bench == {
        "name": "bench",
        "checked": False,
        "error": "probe_command_failed",
        "hits": None,
    }


def test_probe_patterns_catch_keys_but_not_their_own_source():
    source = PROBE.read_text(encoding="utf-8")
    patterns = re.findall(r'"([^"]+)": r"([^"]+)"', source)
    assert len(patterns) == 8
    keys = [
        "sk_live_" + "a" * 24,
        "sk-or-v1-" + "0" * 64,
        "pcsk_" + "b" * 40,
        "AKIA" + "C" * 16,
        "ghp_" + "d" * 36,
        "Bearer " + "e" * 40,
        "-----BEGIN RSA PRIVATE KEY-----",
        "sk-proj-" + "f" * 40,
    ]
    for name, rx in patterns:
        assert not re.search(rx, source), name
    assert all(any(re.search(rx, k) for _, rx in patterns) for k in keys)


class PatDownRoute(PublicDesk):
    def test_missing_cache_is_404(self):
        assert self.request("GET", "/api/public/patdown")[0] == 404

    def test_cache_is_served_without_extra_fields(self):
        cache = {
            "checked_at": "2026-12-31T20:40:00+00:00",
            "secret": "x",
            "sprites": [
                {
                    "name": "lgm",
                    "checked": True,
                    "files_scanned": 9,
                    "patterns": ["sk_"],
                    "counts": {"sk_": 0},
                    "hits": 0,
                    "text": "never",
                }
            ],
        }
        (self.app.root / "patdown.json").write_text(json.dumps(cache), encoding="utf-8")
        code, body = self.request("GET", "/api/public/patdown")
        data = json.loads(body)
        assert code == 200 and "secret" not in data and "text" not in data["sprites"][0]
        assert data["sprites"][0]["hits"] == 0

    def test_broken_cache_is_404_not_500(self):
        (self.app.root / "patdown.json").write_text("{nope", encoding="utf-8")
        assert self.request("GET", "/api/public/patdown")[0] == 404
