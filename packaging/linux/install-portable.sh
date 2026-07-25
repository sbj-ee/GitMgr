#!/usr/bin/env bash
# Install the portable GitMgr bundle into ~/.local.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
INSTALL_DIR="${HOME}/.local/opt/gitmgr"
BIN_DIR="${HOME}/.local/bin"
DESKTOP_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}/applications"
ICON_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}/icons/hicolor/scalable/apps"

mkdir -p "$INSTALL_DIR" "$BIN_DIR" "$DESKTOP_DIR" "$ICON_DIR"
rsync -a --delete "${ROOT}/" "${INSTALL_DIR}/" \
  --exclude install.sh --exclude README.md --exclude gitmgr.desktop
ln -sf "${INSTALL_DIR}/gitmgr" "${BIN_DIR}/gitmgr"
if [[ -f "${ROOT}/gitmgr.svg" ]]; then
  cp "${ROOT}/gitmgr.svg" "${ICON_DIR}/gitmgr.svg"
fi

sed "s|@BINDIR@|${BIN_DIR}|g" "${ROOT}/gitmgr.desktop" \
  > "${DESKTOP_DIR}/gitmgr.desktop"
chmod 644 "${DESKTOP_DIR}/gitmgr.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true
fi

echo "Installed GitMgr to ${INSTALL_DIR}"
echo "Run: gitmgr"
