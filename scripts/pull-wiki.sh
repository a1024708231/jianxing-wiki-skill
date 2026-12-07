#!/usr/bin/env bash
# Read-only update wrapper: fetch and fast-forward ~/jianxing-wiki only; never commits or pushes.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
exec "$HERE/sync-wiki.sh" --pull-only "$@"
