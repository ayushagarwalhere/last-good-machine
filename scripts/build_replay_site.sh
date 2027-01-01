#!/bin/sh
# Static replay of the desk (no backend): copies the built lgm/web into $1 for GitHub Pages.
# The page falls back to replay.json when /api/public is unreachable. Build first: cd web && npm run build.
set -eu
out=${1:?usage: build_replay_site.sh OUT_DIR}
web=$(dirname "$0")/../lgm/web
[ -d "$web/assets" ] || { echo "lgm/web/assets is missing: run npm run build in web/ first" >&2; exit 1; }
mkdir -p "$out"
cp "$web/index.html" "$web/plain.css" "$web/nights.json" "$web/replay.json" "$web/live-receipts.json" "$web/scoreboard.json" "$out/"
cp -R "$web/assets" "$web/art" "$web/fonts" "$out/"
touch "$out/.nojekyll"
echo "replay site in $out"
