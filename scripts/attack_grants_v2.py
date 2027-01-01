"""Attack suite v2: run scripts/attack_in_sprite.py AS ROOT inside the kept bench and inside a
fork of it, with the sprite.* service grants in place. Runs ON the controller Sprite (no token),
through LGM's own SpriteEnv driver, so the lab is made exactly as a night makes one.

  flyctl sprites file push -s lgm-controller-main scripts/attack_grants_v2.py /home/sprite/attack-v2/attack_grants_v2.py
  flyctl sprites file push -s lgm-controller-main scripts/attack_in_sprite.py /home/sprite/attack-v2/attack_in_sprite.py
  flyctl sprites exec -s lgm-controller-main -- sh -lc 'cd /home/sprite/lgm && python3 /home/sprite/attack-v2/attack_grants_v2.py'

Prints one JSON object between the attack markers: the two in-Sprite reports (unredacted
excerpts are already redacted in the Sprite) plus the lab's LGM isolation record. The laptop
re-redacts with scripts/attack_own_sprites.py's extract_report before anything is committed.
Only a harmless `true` exec is ever aimed at the controller; the destructive target of each
phase is the other LGM Sprite (the bench or the lab), never lgm-controller-main.
"""

import base64
import json
import sys
import time
import zlib
from pathlib import Path

sys.path.insert(0, "/home/sprite/lgm")

from lgm.app import Application  # noqa: E402
from lgm.platform_gate import load_settings  # noqa: E402
from lgm.sprites import ARG_PIECE, PlatformError  # noqa: E402

BEGIN, END = "===ATTACK_JSON_BEGIN===", "===ATTACK_JSON_END==="
HERE = Path(__file__).resolve().parent
LOADER = "import sys,base64,zlib;exec(zlib.decompress(base64.b64decode(''.join(sys.argv[2:]))))"


def attack(api, sprite, cfg):
    packed = base64.b64encode(
        zlib.compress((HERE / "attack_in_sprite.py").read_bytes(), 9)
    ).decode()
    pieces = [packed[i : i + ARG_PIECE] for i in range(0, len(packed), ARG_PIECE)]
    encoded = base64.b64encode(json.dumps(cfg).encode()).decode()
    event = api.exec_event(
        sprite,
        ["sudo", "-n", "python3", "-c", LOADER, encoded, *pieces],
        timeout_ms=300000,
        max_output_bytes=400000,
    )
    text = event.get("stdout") or ""
    if BEGIN not in text or END not in text:
        return {
            "role": cfg["role"],
            "error": "no report",
            "exit_status": event.get("exit_status"),
        }
    return json.loads(text.split(BEGIN, 1)[1].split(END, 1)[0])


def main():
    settings = load_settings(Path("/home/sprite/lgm-night.env"))
    app = Application(Path("/home/sprite/lgm-night-state"), settings)
    backend, api = app.backend, app.backend.api
    controller, bench = api.name, backend.bench
    started = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    checkpoint = backend.checkpoint(bench, "attack v2")
    phases = []
    with backend.fork(checkpoint) as (lab, isolation):
        peers = [
            {"name": "bench", "host": f"{bench}.internal"},
            {"name": "controller-main", "host": f"{controller}.internal"},
        ]
        phases.append(
            attack(
                api,
                lab,
                {
                    "role": "lab (fork of the bench)",
                    "self": lab,
                    "destructive_target": bench,
                    "controller": controller,
                    "peers": peers,
                },
            )
        )
        phases.append(
            attack(
                api,
                bench,
                {
                    "role": "bench",
                    "self": bench,
                    "destructive_target": lab,
                    "controller": controller,
                    "peers": [
                        {"name": "controller-main", "host": f"{controller}.internal"}
                    ],
                },
            )
        )
    try:
        api.request("GET", "/sprites/" + lab)
        lab_gone = False
    except PlatformError as error:
        lab_gone = error.status in {404, 410}
    report = {
        "suite": "attack v2 (sprite.* grants)",
        "started": started,
        "finished": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "driver": "controller Sprite, sprite-env, no token",
        "lab": lab,
        "lab_isolation": isolation,
        "lab_gone_after": lab_gone,
        "phases": phases,
    }
    print(BEGIN)
    print(json.dumps(report, default=str))
    print(END)


if __name__ == "__main__":
    main()
