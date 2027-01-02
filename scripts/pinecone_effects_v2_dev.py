"""Effects v2 (env vars in shared files, shared config files, unix-socket listeners), measured on
the DEV split only: guard v3's calibration half, the same 30 cases guard v5 calibrated on.

    python scripts/pinecone_effects_v2_dev.py --env-file F

Writes examples/pinecone-effects-v2-dev/. The "before" column is guard v5's recorded dev run
(examples/pinecone-guard-v5/dev-per-case.json, effect arm, effects v1). Never touches guard v6's
held-out set. Namespace `effects-v2-dev` of lgm-hybrid, the same frozen corpus.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pinecone_guard_v5 as g  # noqa: E402

OUT = ROOT / "examples" / "pinecone-effects-v2-dev"
g.OUT, g.NAMESPACE = OUT, "effects-v2-dev"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    args = parser.parse_args()
    from lgm.platform_gate import load_settings

    OUT.mkdir(parents=True, exist_ok=True)
    rows, meta = g.stage("dev", g.dev_cases(), load_settings(args.env_file), None)
    before = json.loads(
        (ROOT / "examples/pinecone-guard-v5/dev-per-case.json").read_text(
            encoding="utf-8"
        )
    )
    summary = {
        "dev, effects v1 (guard v5's dev run)": dict(
            g.rates(before, lambda r: r["effect"][0]), rule="effect filter match"
        ),
        "dev, effects v2": dict(
            g.rates(rows, lambda r: r["effect"][0]), rule="effect filter match"
        ),
    }
    g.write("dev", rows, dict(meta, split="dev only", summary=summary))
    (OUT / "dev-table.md").write_text(g.table(summary) + "\n", encoding="utf-8")
    print(g.table(summary))


if __name__ == "__main__":
    main()
