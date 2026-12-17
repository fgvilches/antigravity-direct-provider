#!/usr/bin/env bash
set -euo pipefail

ID="antigravity"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOME_DIR="${HERMES_HOME:-$HOME/.hermes}"

DEST="$HOME_DIR/plugins/model-providers/$ID"

echo "Installing $ID from $REPO"

# When the repo already lives at the install path, copying would be a no-op self-copy.
if [ -d "$DEST" ] && [ "$(cd "$REPO" && pwd -P)" = "$(cd "$DEST" && pwd -P)" ]; then
  echo "Already in place: $DEST"
else
  mkdir -p "$DEST/tests"
  cp "$REPO/plugin.yaml" "$REPO/__init__.py" "$REPO/README.md" "$DEST/"
  cp "$REPO"/tests/*.py "$DEST/tests/"
fi

if command -v hermes >/dev/null 2>&1; then
  hermes plugins enable "$ID" || true
else
  echo "hermes CLI not found: enable the plugin manually."
fi

echo "OK. Sign in with 'agy login', then pick it: /model antigravity"
echo "Verify with: $REPO/scripts/verify.sh"
