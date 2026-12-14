#!/usr/bin/env bash
# Install GitMgr into the current user environment.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PREFIX="${HOME}/.local"
USE_PIPX=0

usage() {
  cat <<EOF
Usage: $(basename "$0") [--pipx] [--prefix DIR]

Install GitMgr for the current user.

Options:
  --pipx       Install with pipx (recommended when available)
  --prefix DIR Install prefix for pip --user (default: ~/.local)
  -h, --help   Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --pipx) USE_PIPX=1; shift ;;
    --prefix) PREFIX="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required." >&2
  exit 1
fi

if [[ "$(uname -s)" == "Linux" ]]; then
  if ! ldconfig -p 2>/dev/null | grep -q "libgit2.so"; then
    cat >&2 <<EOF
Warning: libgit2 was not detected on this system.
On Debian/Ubuntu install it first, for example:
  sudo apt install libgit2-dev git
On Fedora:
  sudo dnf install libgit2-devel git
EOF
  fi
fi

cd "$ROOT"

if [[ "$USE_PIPX" -eq 1 ]]; then
  if ! command -v pipx >/dev/null 2>&1; then
    echo "pipx is not installed. Install it or rerun without --pipx." >&2
    exit 1
  fi
  pipx install --force "$ROOT"
else
  python3 -m pip install --user --upgrade pip
  python3 -m pip install --user --upgrade "$ROOT"
fi

DESKTOP_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}/applications"
ICON_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}/icons/hicolor/scalable/apps"
mkdir -p "$DESKTOP_DIR" "$ICON_DIR"
cp "${ROOT}/src/gitmgr/resources/icons/logo.svg" "${ICON_DIR}/gitmgr.svg"
HICOLOR_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}/icons/hicolor"
# Small sizes use the simplified logo, drawn for legibility at that size.
for size in 16 24 32 48; do
  png="${ROOT}/packaging/icons/png/gitmgr-${size}.png"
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
sed "s|@BINDIR@|${PREFIX}/bin|g" "${ROOT}/packaging/linux/gitmgr.desktop" \
  > "${DESKTOP_DIR}/gitmgr.desktop"
chmod 644 "${DESKTOP_DIR}/gitmgr.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true
fi

cat <<EOF

GitMgr installed.

Run:
  gitmgr
  gitmgr /path/to/repo

EOF
