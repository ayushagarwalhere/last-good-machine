"""Docker baseline: the same night and the same investigation, with Docker instead of Sprites.

Answers "couldn't this be Docker plus git?" with numbers from this script only.

The real Controller records lgm/fixture.py's sample night (6 actions, padded to N with no-op commands) in a long-running
container (the bench), `docker commit`s after every action, and its real bisect runs
each lab as `docker run --network none` from a committed image. The same fixed
lgm/worker.py runs inside the containers, so reads, writes, commands and both
project checks are the code the Sprite path uses.

    python scripts/docker_baseline.py                 # N=7, writes examples/docker-baseline/results.json
    python scripts/docker_baseline.py --keep          # leave containers/images for inspection
    python scripts/docker_baseline.py --dry-run       # print the plan, run nothing

Set DOCKER to the docker CLI if it is not on PATH.
"""

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import night_bench  # noqa: E402

from lgm.cloud import SpriteBackend  # noqa: E402
from lgm.common import LGMError, identifier  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "python:3.12-slim"
WINDOWS_DOCKER = "C:/Program Files/Docker/Docker/resources/bin/docker.exe"


def docker_cli():
    found = os.environ.get("DOCKER") or shutil.which("docker")
    if not found and Path(WINDOWS_DOCKER).is_file():
        found = WINDOWS_DOCKER
    return found


class Docker:
    def __init__(self, cli, tag):
        self.cli, self.tag = cli, tag
        self.containers, self.images = set(), []

    def run(self, *args, stdin=None, timeout=180):
        proc = subprocess.run(
            [self.cli, *args],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if proc.returncode:
            raise LGMError(f"docker {args[0]} failed: {proc.stderr.strip()[:300]}")
        return proc.stdout.strip()

    def exec_python(self, name, code, *args, max_output_bytes=65536, timeout_ms=45000):
        # Same contract as Sprites.exec_python: one JSON object on stdout.
        out = self.run(
            "exec",
            "-i",
            name,
            "python3",
            "-",
            *args,
            stdin=code,
            timeout=timeout_ms / 1000,
        )
        return json.loads(out)


class DockerBackend(SpriteBackend):
    """SpriteBackend's worker-driven read/write/perform/check over `docker exec`.

    Only the machine lifecycle differs: container = bench, `docker commit` = checkpoint,
    `docker run --network none` from that image = lab.
    """

    kind = "docker-baseline"

    def __init__(self, store, docker, prefixes):
        # Deliberately skips SpriteBackend.__init__: no gate receipt or token for Docker.
        self.store, self.api = store, docker
        self.prefixes = list(prefixes)
        self.code = (ROOT / "lgm/worker.py").read_text(encoding="utf-8")
        self.controller = None
        self.checkpoints = {}

    def start(self, name, image, network=None):
        args = ["run", "-d", "--name", name, "--label", "lgm-baseline=" + self.api.tag]
        if network:
            args += ["--network", network]
        self.api.run(*args, image, "sleep", "infinity")
        self.api.containers.add(name)

    def create(self):
        machine = identifier("lgm-workbench")
        self.start(machine, IMAGE)
        return machine

    def checkpoint(self, machine, label=""):
        key = identifier("checkpoint")
        image = f"lgm-baseline/{self.api.tag}:{key}"
        self.api.run("commit", "-m", label[:200], machine, image)
        self.api.images.append(image)
        self.checkpoints[key] = image
        return key

    @contextmanager
    def fork(self, checkpoint):
        lab = identifier("lgm-lab")
        self.start(lab, self.checkpoints[checkpoint], network="none")
        try:
            yield lab, {"kind": "docker-network-none", "host_egress_verified": False}
        finally:
            self.api.run("rm", "-f", lab)
            self.api.containers.discard(lab)

    def checkpoint_read(self, checkpoint, path):
        with self.fork(checkpoint) as (lab, _):
            return self.read(lab, path)


def layer_bytes(docker, image):
    """Bytes of the image's newest layer (what one docker commit added)."""
    return int(
        docker.run(
            "history", "--human=false", "--format", "{{.Size}}", image
        ).splitlines()[0]
    )


def disk_usage(docker, image):
    return json.loads(
        docker.run("images", image, "--format", "{{json .}}").splitlines()[0]
    ).get("Size")


def images_disk(docker):
    rows = [
        json.loads(line)
        for line in docker.run("system", "df", "--format", "{{json .}}").splitlines()
    ]
    return next((r.get("Size") for r in rows if r.get("Type") == "Images"), None)


def plan(n):
    return [
        f"docker run -d --name lgm-workbench-* {IMAGE} sleep infinity   (the bench)",
        "docker exec -i <bench> python3 - <worker request>   (write the sample night's 5 files, incl. ~/.local/bin/lgm-report)",
        "baseline check B, then docker commit <bench> lgm-baseline/<tag>:<checkpoint>",
        f"{n} actions through Controller.act; docker commit after each one that runs or writes",
        "final checks A and B, docker commit",
        "Controller.investigate: each lab = docker run -d --network none <committed image>, check B, docker rm -f",
        "egress probe (lgm/probes/network.py) in one --network none lab",
        "sweep: one --network none lab per committed image, checks A and B",
        "docker image inspect / docker system df for image disk growth",
        "docker rm -f all containers and docker rmi all lgm-baseline images (unless --keep)",
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--n", type=int, default=7)
    parser.add_argument(
        "--out", type=Path, default=ROOT / "examples/docker-baseline/results.json"
    )
    parser.add_argument(
        "--keep", action="store_true", help="keep containers and images"
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.dry_run:
        print(f"docker baseline dry run (N={args.n}); nothing is executed")
        for i, step in enumerate(plan(args.n), 1):
            print(f"{i:2}. {step}")
        return 0
    cli = docker_cli()
    if not cli:
        print("docker CLI not found; set DOCKER", file=sys.stderr)
        return 2
    docker = Docker(cli, identifier("night").replace("_", "-").lower())
    version = docker.run(
        "version", "--format", "{{.Server.Version}} {{.Server.Os}}/{{.Server.Arch}}"
    )
    disk_before = images_disk(docker)
    base_size = disk_usage(docker, IMAGE)
    state = tempfile.mkdtemp(prefix="lgm-docker-")
    try:
        from lgm.store import Store

        backend = DockerBackend(
            Store(Path(state) / "controller"),
            docker,
            ["project-a", "project-b", ".local/bin", "shared"],
        )
        is_lab = lambda machine: machine.startswith("lgm-lab")  # noqa: E731
        total_start = time.perf_counter()
        night = night_bench.run_night(state, backend, args.n, is_lab)
        total_s = time.perf_counter() - total_start
        result = night.result

        # Network: the same fixed probe the Sprite labs run, in one --network none lab.
        probe_code = (ROOT / "lgm/probes/network.py").read_text(encoding="utf-8")
        first = next(iter(backend.checkpoints))
        with backend.fork(first) as (lab, _):
            network = docker.exec_python(lab, probe_code)

        # Every committed image as a lab, both project checks.
        contracts = backend.store.get("run", night.run_id)["contracts"]
        sweep = []
        for key in list(backend.checkpoints):
            start = time.perf_counter()
            with backend.fork(key) as (lab, _):
                ready = time.perf_counter() - start
                passed = {
                    name: backend.check(lab, contracts[name])["passed"]
                    for name in ("a", "b")
                }
            sweep.append(
                {
                    "start_s": ready,
                    "start_check_s": time.perf_counter() - start,
                    "passed": passed,
                }
            )

        sizes = [layer_bytes(docker, image) for image in docker.images]
        last_usage = disk_usage(docker, docker.images[-1])
        disk_after = images_disk(docker)
        out = {
            "what": "Docker baseline for the Last Good Machine sample night (lgm/fixture.py, culprit delete-helper)",
            "generated_by": "scripts/docker_baseline.py",
            "measured_at": time.strftime(
                "%Y-%m-%d %H:%M IST", time.gmtime(time.time() + 19800)
            ),
            "docker_server": version,
            "client_os": platform.system(),
            "base_image": IMAGE,
            "base_image_disk_usage": base_size,
            "flow": "real Controller.act + Controller.investigate; checkpoint = docker commit; lab = docker run --network none",
            "night": result,
            "end_to_end_s": round(total_s, 3),
            "lab_sweep_both_checks": {
                "labs": len(sweep),
                "start_s": night_bench.stats([s["start_s"] for s in sweep]),
                "start_plus_checks_s": night_bench.stats(
                    [s["start_check_s"] for s in sweep]
                ),
                "b_passed_by_state": [s["passed"]["b"] for s in sweep],
            },
            "lab_network_probe": network,
            "image_disk": {
                "committed_images": len(sizes),
                "total_commit_layer_bytes": sum(sizes),
                "per_commit_layer_bytes": sizes,
                "last_image_disk_usage": last_usage,
                "docker_system_df_images_before": disk_before,
                "docker_system_df_images_after": disk_after,
                "note": "each docker commit adds one layer (docker history); a 5-file workspace keeps layers small, a real home directory would not; images stay on disk until docker rmi",
            },
            "what_docker_does_not_do_the_same_way": [
                "Whole-machine state: only files we copied into the container exist there. ~/.local/bin/lgm-report is "
                "in the image because this script wrote it; a real dev box's home, dotfiles, caches and installed "
                "tools are not in a container unless you build them in.",
                "docker commit snapshots the filesystem only; it pauses the container while it copies and does not "
                "capture running processes or memory. A lab is a new container from the image, not a fork of a "
                "running VM.",
                "--network none removes all networking. There is no built-in per-domain egress policy that labs "
                "inherit from the bench, and no egress audit log; a container can share the host kernel.",
                "Every commit is a new image layer kept on disk until someone runs docker rmi (see image_disk).",
                "No connector gateway: credentials for Box/Pinecone/Deepgram would have to be mounted or passed in.",
            ],
        }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(out, indent=2) + "\n"
        if state in text or str(ROOT) in text or str(Path.home()) in text:
            raise LGMError("Results would contain a host path")
        args.out.write_text(text, encoding="utf-8")
        print(text)
        return 0
    finally:
        shutil.rmtree(state, ignore_errors=True)
        if not args.keep:
            for name in list(docker.containers):
                subprocess.run(
                    [cli, "rm", "-f", name], capture_output=True, check=False
                )
            for image in docker.images:
                subprocess.run(
                    [cli, "rmi", "-f", image], capture_output=True, check=False
                )


if __name__ == "__main__":
    raise SystemExit(main())
