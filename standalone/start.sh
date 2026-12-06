#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$HOME/Library/Application Support/dsh-book-audio/venv/bin/python"
if [ ! -x "$PY" ]; then
  echo "还没装环境，请先运行： ./setup.sh" >&2
  exit 1
fi
exec "$PY" "$DIR/server.py"
