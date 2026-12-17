#!/usr/bin/env bash
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOME_DIR="${HERMES_HOME:-$HOME/.hermes}"

# The suite imports Hermes' own tree (providers / agent). The checkout may live outside
# the profile home, so look for a directory containing hermes-agent/agent/account_usage.py
# up from the repo first, then under HERMES_HOME and $HOME/.hermes — the same search the
# tests do themselves.
HERMES_AGENT=""
probe="$REPO"
while [ "$probe" != "/" ]; do
  if [ -f "$probe/hermes-agent/agent/account_usage.py" ]; then
    HERMES_AGENT="$probe/hermes-agent"
    break
  fi
  probe="$(dirname "$probe")"
done
if [ -z "$HERMES_AGENT" ]; then
  for base in "$HOME_DIR" "$HOME/.hermes"; do
    if [ -f "$base/hermes-agent/agent/account_usage.py" ]; then
      HERMES_AGENT="$base/hermes-agent"
      break
    fi
  done
fi

if [ -n "$HERMES_AGENT" ]; then
  # Pick the first interpreter that can import Hermes' provider registry.
  has_providers() { [ -x "$1" ] && "$1" -c 'import providers' >/dev/null 2>&1; }

  candidates=()
  if [ -n "${HERMES_PYTHON:-}" ]; then candidates+=("$HERMES_PYTHON"); fi
  candidates+=(
    "$HERMES_AGENT/.venv/bin/python"
    "$HERMES_AGENT/venv/bin/python"
    "/Applications/Hermes Agent.app/Contents/Resources/agent-payload/venv/bin/python"
  )
  if HERMES_BIN="$(command -v hermes 2>/dev/null)"; then
    # The hermes launcher's shebang names the venv python it runs with.
    shebang="$(head -n 1 "$HERMES_BIN" 2>/dev/null | sed -n 's/^#![[:space:]]*//p')"
    if [ -n "$shebang" ]; then candidates+=("${shebang%% *}"); fi
    candidates+=("$(dirname "$HERMES_BIN")/python" "$(dirname "$HERMES_BIN")/../venv/bin/python")
  fi
  candidates+=("$(command -v python3 || true)")

  PY=""
  for c in "${candidates[@]}"; do
    if [ -n "$c" ] && has_providers "$c"; then PY="$c"; break; fi
  done
  if [ -z "$PY" ]; then
    echo "error: no python able to import Hermes' providers (set HERMES_PYTHON)." >&2
    exit 1
  fi
  echo "Using $PY"
  (cd "$REPO" && "$PY" tests/test_antigravity.py)
else
  echo "warning: hermes-agent tree not found; test suite skipped." >&2
  echo "         set HERMES_HOME (or clone hermes-agent under \$HOME/.hermes) to run it." >&2
fi

if command -v hermes >/dev/null 2>&1; then
  hermes plugins validate "$REPO"
else
  echo "warning: hermes CLI not found; 'hermes plugins validate' skipped." >&2
fi

echo "verify: OK"
