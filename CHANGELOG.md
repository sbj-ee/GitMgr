# Changelog

GitMgr's version comes from its git tag (`vX.Y.Z`); there is no version file.
Each release needs a `## X.Y.Z` heading here before it is tagged (the release
workflow checks for it).

## 2.3.0 - unreleased

### Added
- **In-app updates.** Help ▸ Check for Updates asks GitHub for the latest
  release, and GitMgr also checks on its own at most once a day (turn it off
  in Preferences ▸ General ▸ Updates). The standalone Linux bundle downloads
  the new version, checks its minisign signature and SHA-256 checksum, puts
  it in place of the installed copy, and restarts. Copies that run from
  Python (a clone, pip, pipx, and all macOS installs) show the release and
  how to update instead. "Skip This Version" keeps automatic checks quiet
  until a newer release comes out.
- The release workflow writes `SHA256SUMS` and signs it (and each bundle)
  with GitMgr's own minisign key, key ID `7C2D117D47733240`. Publishing
  fails if the signing secrets are missing, so no unsigned release goes out.
- A CI workflow runs the test suite (offscreen) on every pull request.

## 2.2.1 - 2026-12-14

### Fixed
- The Linux bundle is built on Ubuntu 22.04, so it runs on older glibc.

## 2.2.0 - 2026-12-14

### Changed
- Pull requests #1 to #18: faster History, diff and commit panel fixes, new
  icons, version from git tags, External Diff on Linux and macOS, and more.
  See the [release notes](https://github.com/sbj-ee/GitMgr/releases/tag/v2.2.0).
