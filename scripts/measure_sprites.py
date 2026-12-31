"""Sprites side of the Docker baseline table: the same night, the same investigation.

The real Controller records lgm/fixture.py's sample night on a Sprite workbench,
checkpoints after every action through the Sprites API, and its real bisect forks
each lab from a checkpoint (labs are born deny-all by inheriting the bench policy).
N=7, 24 and 50 pad the 6-action night with no-op commands around the culprit.

    python scripts/measure_sprites.py --dry-run           # default: plan + harness on the local simulator, no network
    python scripts/measure_sprites.py --live --bench lgm-workbench-bench
    python scripts/measure_sprites.py --live --n 7        # temporary workbench, deleted afterwards

Needs SPRITES_TOKEN and LGM_PLATFORM_RECEIPT (a real passed gate receipt) in the
environment or .env. The driver is this desktop process talking to the HTTPS API, so
every number includes desktop-to-API latency. Free plan: at most 3 Sprites; with
--bench the run uses the bench plus one lab at a time (controller makes 3).
Writes examples/sprites-measured/results.json (no host paths, no token).
"""

import argparse
import json
import platform
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import night_bench  # noqa: E402

from lgm.platform_gate import load_settings  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PREFIXES = ["project-a", "project-b", ".local/bin", "shared"]
POLICY_REPEATS = 3


def plan(ns, bench):
    target = bench or "a new lgm-workbench-* Sprite per N (deleted afterwards)"
    return [
        f"workbench: {target}",
        f"POST /v1/sprites/{{bench}}/policy/network deny-all, GET read-back (timed x{POLICY_REPEATS} = policy apply s)",
        "write the 5 sample files through POST /v1/sprites/{bench}/exec (lgm/worker.py)",
        "baseline check B; POST /checkpoint + GET /checkpoints/{id} (timed = checkpoint ms)",
        f"for N in {ns}: N actions via Controller.act, a checkpoint after each one that runs or writes",
        "final checks A and B, checkpoint",
        "Controller.investigate: per lab POST /fork (timed = fork s), policy read-back, isolation, "
        "egress probe (lab ready = fork+wake s), check B (lab check s), DELETE lab",
        "results -> examples/sprites-measured/results.json",
    ]


def timed_policy(backend, machine):
    times = []
    for _ in range(POLICY_REPEATS):
        start = time.perf_counter()
        backend.deny_all(machine)
        times.append(time.perf_counter() - start)
    return night_bench.stats(times)


def live_backend(state, settings, bench):
    from lgm.cloud import SpriteBackend
    from lgm.store import Store

    backend = SpriteBackend(
        Store(Path(state) / "controller"),
        settings["SPRITES_TOKEN"],
        settings["LGM_PLATFORM_RECEIPT"],
        PREFIXES,
    )
    fork_s = []
    original = backend.fork_call

    def fork_call(*args):
        start = time.perf_counter()
        try:
            return original(*args)
        finally:
            fork_s.append(time.perf_counter() - start)

    backend.fork_call = fork_call
    created = []
    if bench:
        backend.create = lambda: bench  # reuse the persistent bench, no new Sprite
    else:
        make = backend.create

        def create():
            created.append(make())
            return created[-1]

        backend.create = create
    return backend, fork_s, created


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--n", type=int, action="append", help="night sizes (default 7, 24, 50)"
    )
    parser.add_argument("--bench", help="existing persistent workbench Sprite to reuse")
    parser.add_argument(
        "--live", action="store_true", help="really create checkpoints/labs on Sprites"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="default: no network, local simulator"
    )
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument(
        "--out", type=Path, default=ROOT / "examples/sprites-measured/results.json"
    )
    args = parser.parse_args()
    ns = args.n or [7, 24, 50]
    live = args.live and not args.dry_run
    if not live:
        print(
            "Sprites measurement dry run: no network, no token read. Steps a live run takes:"
        )
        for i, step in enumerate(plan(ns, args.bench), 1):
            print(f"{i:2}. {step}")
        print(
            "Checking the harness on the local simulator (these are NOT Sprite numbers):"
        )
    settings = load_settings(args.env_file) if live else {}
    if live and not (
        settings.get("SPRITES_TOKEN") and settings.get("LGM_PLATFORM_RECEIPT")
    ):
        print(
            "Set SPRITES_TOKEN and LGM_PLATFORM_RECEIPT (env or .env)", file=sys.stderr
        )
        return 2
    nights = []
    for n in ns:
        state = tempfile.mkdtemp(prefix="lgm-measure-")
        try:
            if live:
                backend, fork_s, created = live_backend(state, settings, args.bench)
            else:
                from lgm.backends import LocalBackend

                backend, fork_s, created = LocalBackend(Path(state) / "sim"), [], []
            try:
                night = night_bench.run_night(
                    state, backend, n, lambda m: m.startswith("lgm-lab") or not live
                )
                if live:
                    night.result["policy_apply_s"] = timed_policy(
                        backend, night.machine
                    )
                    night.result["fork_s"] = night_bench.stats(fork_s)
            finally:
                for machine in created:
                    backend.delete_owned(machine)
            nights.append(night.result)
            print(json.dumps(night.result))
        finally:
            shutil.rmtree(state, ignore_errors=True)
    if not live:
        print("Dry run complete; nothing written.")
        return 0
    out = {
        "what": "Sprites timings for the Last Good Machine sample night (lgm/fixture.py, culprit delete-helper)",
        "generated_by": "scripts/measure_sprites.py --live",
        "measured_at": time.strftime(
            "%Y-%m-%d %H:%M IST", time.gmtime(time.time() + 19800)
        ),
        "driver": "desktop process over the Sprites HTTPS API (includes desktop-to-API latency)",
        "client_os": platform.system(),
        "bench": "persistent" if args.bench else "temporary workbench per night",
        "flow": "real Controller.act + Controller.investigate; checkpoint = Sprites checkpoint; lab = fork, born deny-all",
        "nights": nights,
    }
    text = json.dumps(out, indent=2) + "\n"
    if (
        str(ROOT) in text
        or str(Path.home()) in text
        or settings["SPRITES_TOKEN"] in text
    ):
        raise SystemExit("Results would contain a host path or the token")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print("Wrote", args.out.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
