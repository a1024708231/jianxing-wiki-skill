#!/usr/bin/env bash
# Daily Git sync wrapper for macOS / Linux / Git Bash.
# Delegates to cross-platform scripts/sync-wiki.py targeting ~/jianxing-wiki.
# Pass --pull-only for read-only devices.
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
HERE="$(cd "$(dirname "$0")" && pwd)"

if command -v python3 >/dev/null 2>&1; then
  PY="python3"
elif command -v python >/dev/null 2>&1; then
  PY="python"
else
  printf 'WIKI_SYNC: python3 is required to run %s/sync-wiki.py\n' "$HERE" >&2
  exit 1
fi

exec "$PY" "$HERE/sync-wiki.py" "$@"
