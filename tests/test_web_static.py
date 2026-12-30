import json
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "lgm" / "web"
ALLOWED_EXTERNAL = ("https://github.com/",)


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


def test_headline_is_on_the_first_screen():
    assert "Your agent dropped one stitch last night." in read("index.html")


def test_no_external_assets():
    html = read("index.html")
    for url in re.findall(r'(?:src|href)="([^"]+)"', html):
        if re.match(r"^[a-z]+:", url) and not url.startswith("data:"):
            assert url.startswith(ALLOWED_EXTERNAL), url
        assert not url.startswith("/"), (
            "use relative URLs so the folder works as a static site: " + url
        )
    assert "@import" not in read("style.css")
    assert not re.search(r"url\(\s*['\"]?(https?:)?//", read("style.css"))


def test_static_replay_is_wired_and_honest():
    app = read("app.js")
    assert "replay.json" in app and "live-receipts.json" in app
    replay = json.loads(read("replay.json"))
    assert replay["evidence"] == "sample-replay"
    assert replay["featured"]["actions"]
    # REAL SPRITE RUN is only ever shown when the desk itself says sprite-live.
    assert "pub?.evidence === 'sprite-live'" in app


def test_spoken_replies_are_off_by_default():
    html = read("index.html")
    assert re.search(r'<input id="speak" type="checkbox">', html)
    assert "speak: $('speak').checked" in read("app.js")


def test_public_text_floor_is_14px():
    css = read("style.css")
    sizes = [int(s) for s in re.findall(r"font(?:-size)?:[^;]*?\b(\d+)px", css)]
    assert sizes and min(sizes) >= 14, sorted(sizes)[:5]
