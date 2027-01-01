# Changelog

GitMgr's version comes from its git tag (`vX.Y.Z`); there is no version file.
Each release needs a `## X.Y.Z` heading here before it is tagged (the release
workflow checks for it).

## 2.4.0 - unreleased

### Changed
- **Commits run through `git commit`**, so pre-commit, commit-msg and other
  commit hooks now apply, and a failing hook stops the commit and shows its
  output. Commits and merges run in the background.
- Merging and pulling refuse to start with staged changes that would end up in
  the merge commit.
- Aborting a merge asks first.

### Fixed
- **Uncommitted work is no longer overwritten** by a fast-forward pull or
  merge, a pull with rebase, or an interactive rebase. Edits to other files
  are kept; if a changed file would be overwritten, nothing happens and
  GitMgr says so.
- Aborting a merge no longer deletes untracked files, and undoing a merge
  keeps unrelated edits.
- "Force push with lease" refuses to delete commits that only a background
  fetch has seen.
- Staging, discarding and resolving files apply clean/smudge filters, so Git
  LFS files are committed as pointers.
- A push the server rejects is reported as an error.
- "Delete stale branches" deletes them; it used to fail for every branch.
- Temporary files for external diff and merge tools are removed on exit.

### Security
- Checking out a file from an old commit, discarding, and resolving conflicts
  no longer write through symbolic links, which let a malicious repository
  overwrite files outside it.
- HTTPS logins are no longer sent to `http://` remotes, or to another host when
  a token test is redirected.
- "Verify Remote Access" no longer puts the token on a command line or lets a
  URL be read as a git option.
- Logins embedded in a remote URL are kept out of web links and logs.
- "Open Terminal" with xterm no longer passes the folder name to a shell.
- GitHub Actions are pinned to commits, and release builds install exact,
  hash-checked dependencies.
- CI also tests Python 3.11 and 3.13 and macOS, and lints the code.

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
