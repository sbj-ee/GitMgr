#!/usr/bin/env bash
# Build a standalone Linux distribution tarball for GitMgr.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ ! -d .venv ]]; then
  echo "Create a virtual environment first: python3 -m venv .venv" >&2
  exit 1
fi

# shellcheck disable=SC1091
source .venv/bin/activate

python -m pip install -q -e ".[dev]"

VERSION="$(git describe --tags --always | sed 's/^v//')"
ARCH="$(uname -m)"
DIST_NAME="gitmgr-${VERSION}-linux-${ARCH}"
BUILD_DIR="${ROOT}/dist/${DIST_NAME}"

echo "Building GitMgr ${VERSION} for linux/${ARCH}..."
rm -rf "${ROOT}/build/gitmgr" "${ROOT}/dist/gitmgr" "${BUILD_DIR}"

pyinstaller --noconfirm --clean "${ROOT}/packaging/gitmgr.spec"

rm -rf "${BUILD_DIR}"
mkdir -p "${BUILD_DIR}"
cp -a "${ROOT}/dist/gitmgr/." "${BUILD_DIR}/"
cp "${ROOT}/packaging/linux/gitmgr.desktop" "${BUILD_DIR}/"
cp "${ROOT}/packaging/linux/install-portable.sh" "${BUILD_DIR}/install.sh"
cp "${ROOT}/src/gitmgr/resources/icons/logo.svg" "${BUILD_DIR}/gitmgr.svg"
mkdir -p "${BUILD_DIR}/icons"
cp "${ROOT}"/packaging/icons/png/gitmgr-{16,24,32,48}.png "${BUILD_DIR}/icons/"
cp "${ROOT}/README.md" "${BUILD_DIR}/"

tar -C "${ROOT}/dist" -czf "${ROOT}/dist/${DIST_NAME}.tar.gz" "${DIST_NAME}"

echo
echo "Built:"
echo "  ${ROOT}/dist/${DIST_NAME}.tar.gz"
echo "  ${BUILD_DIR}/gitmgr"
