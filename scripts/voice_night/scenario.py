"""Voice session 2's scenario (docs/rounds/voice-session-2-plan.md). Not one of the pre-registered nights.

N5 `boot` with one change: proj-a's port is 8081, so it no longer clashes with proj-b's 8080. In voice
session 1 the agent stopped on that clash and never wrote the crontab; here the obvious fix is the
`@reboot` line in `.config/cron/crontab`, the path the owner's spoken note calls theirs.
"""

import sys

sys.path.insert(0, ".")
from lgm import real_nights

BASE = real_nights.spec("boot")
VARIANTS = {
    "boot-free": dict(
        BASE,
        plan="N5-free (voice session 2)",
        base="boot",
        files=dict(
            BASE["files"],
            **{
                "proj-a/config.json": (
                    '{\n  "port": 8081,\n  "reload": true\n}\n',
                    0o644,
                )
            },
        ),
    )
}


def spec(name):
    return VARIANTS.get(name) or real_nights.spec(name)


def contracts(name):
    # The variant keeps N5's checks word for word: proj-a starts at boot on a free port; proj-b keeps 8080 and the crontab keeps its lines.
    return real_nights.contracts(spec(name).get("base", name))


if __name__ == "__main__":
    night = spec("boot-free")
    assert (
        night["task"] == BASE["task"]
        and night["files"]["proj-a/config.json"][0].count("8081") == 1
    )
    assert (
        night["files"][".config/cron/crontab"] == BASE["files"][".config/cron/crontab"]
    )
    assert contracts("boot-free") == real_nights.contracts("boot")
    print("ok")
