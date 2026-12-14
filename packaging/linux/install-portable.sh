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
  --exclude install.sh --exclude README.md --exclude gitmgr.desktop \
  --exclude /icons
ln -sf "${INSTALL_DIR}/gitmgr" "${BIN_DIR}/gitmgr"
if [[ -f "${ROOT}/gitmgr.svg" ]]; then
  cp "${ROOT}/gitmgr.svg" "${ICON_DIR}/gitmgr.svg"
fi
HICOLOR_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}/icons/hicolor"
# Small sizes use the simplified logo, drawn for legibility at that size.
for size in 16 24 32 48; do
  png="${ROOT}/icons/gitmgr-${size}.png"
  if [[ -f "$png" ]]; then
    mkdir -p "${HICOLOR_DIR}/${size}x${size}/apps"
    cp "$png" "${HICOLOR_DIR}/${size}x${size}/apps/gitmgr.png"
  fi
done
# Refresh the icon cache (if one exists or the tool is available) so the
# desktop picks up a changed icon instead of a cached older one.
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t -q "$HICOLOR_DIR" >/dev/null 2>&1 || true
fi

sed "s|@BINDIR@|${BIN_DIR}|g" "${ROOT}/gitmgr.desktop" \
  > "${DESKTOP_DIR}/gitmgr.desktop"
chmod 644 "${DESKTOP_DIR}/gitmgr.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true
fi

echo "Installed GitMgr to ${INSTALL_DIR}"
echo "Run: gitmgr"
