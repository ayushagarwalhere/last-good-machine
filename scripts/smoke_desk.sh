#!/bin/sh
# Smoke test of the live desk's public endpoints (every track's "Try it" once, no token).
# Usage: sh scripts/smoke_desk.sh [URL] [--no-voice] [--no-drill] [--json OUT]
# Reads .env (if present) only to check that none of its ids appear in a response; prints none.
set -eu
cd "$(dirname "$0")/.."
ENV_ARG=""
[ -f .env ] && ENV_ARG="--env .env"
# shellcheck disable=SC2086
exec python scripts/smoke_desk.py "$@" $ENV_ARG
