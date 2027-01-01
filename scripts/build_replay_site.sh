#!/bin/sh
# Static replay of the desk (no backend): copies lgm/web into $1 for GitHub Pages.
# The page falls back to replay.json when /api/public is unreachable.
set -eu
out=${1:?usage: build_replay_site.sh OUT_DIR}
web=$(dirname "$0")/../lgm/web
mkdir -p "$out/fonts" "$out/vendor"
cp "$web/index.html" "$web/app.js" "$web/style.css" "$web/stitch.js" "$web/satin-worker.js" "$web/nights.json" "$web/replay.json" "$web/live-receipts.json" "$out/"
cp "$web/fonts/"* "$out/fonts/"
cp "$web/vendor/"* "$out/vendor/"
touch "$out/.nojekyll"
echo "replay site in $out"
