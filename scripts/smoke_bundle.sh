#!/usr/bin/env bash
# Smoke-test a built Linux bundle: start the frozen app headless, build the
# real main window and open a throw-away repository.
#
# Usage: scripts/smoke_bundle.sh <gitmgr-*-linux-*.tar.gz | unpacked bundle dir>
#
# Catches what `gitmgr --version` cannot (e.g. an import-time crash in code
# that only loads once the GUI starts). Needs no display (Qt offscreen) and
# keeps all state in a temp dir, so it is safe on a developer machine.
set -euo pipefail

SRC="${1:?usage: smoke_bundle.sh <bundle.tar.gz|bundle-dir>}"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/gitmgr-smoke.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

if [[ -d "$SRC" ]]; then
  BUNDLE="$(cd "$SRC" && pwd)"
else
  tar -xzf "$SRC" -C "$WORK"
  BUNDLE="$(find "$WORK" -mindepth 1 -maxdepth 1 -type d -name 'gitmgr-*' | head -n1)"
fi
BIN="$BUNDLE/gitmgr"
[[ -x "$BIN" ]] || { echo "no executable at $BIN" >&2; exit 2; }

# Test repository with one commit, a modified file and an untracked file.
REPO="$WORK/smoke-repo"
git init -q -b main "$REPO"
echo one > "$REPO/a.txt"
git -C "$REPO" add a.txt
git -C "$REPO" -c user.name=Smoke -c user.email=smoke@example.com commit -q -m "initial"
echo two >> "$REPO/a.txt"
echo new > "$REPO/b.txt"

"$BIN" --version

# Isolated home so QSettings/config of the real user are never touched.
HOME="$WORK/home" XDG_CONFIG_HOME="$WORK/home/.config" \
QT_QPA_PLATFORM=offscreen \
  timeout 120 "$BIN" --smoke-test "$REPO"
echo "bundle smoke test passed: $BIN"
