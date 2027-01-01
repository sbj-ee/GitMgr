# Releasing GitMgr

1. Add a `## X.Y.Z - YYYY-MM-DD` heading to `CHANGELOG.md` (the release
   workflow refuses a tag without one) and merge it to `main`.
2. Tag and push: `git tag vX.Y.Z && git push origin vX.Y.Z`.
3. `.github/workflows/release.yml` builds `gitmgr-X.Y.Z-linux-x86_64.tar.gz` on
   Ubuntu 22.04, then the `publish` job (in the `release` environment) writes
   `SHA256SUMS`, signs it and the bundle with minisign, checks every signature
   against the public key in `src/gitmgr/core/update_signing_key.py`, and
   creates the GitHub Release with:

       gitmgr-X.Y.Z-linux-x86_64.tar.gz
       gitmgr-X.Y.Z-linux-x86_64.tar.gz.minisig
       SHA256SUMS
       SHA256SUMS.minisig      trusted comment "GitMgr vX.Y.Z SHA256SUMS"

The in-app updater installs nothing unless `SHA256SUMS.minisig` verifies
against the compiled-in key with that exact trusted comment and the bundle
matches `SHA256SUMS`.

## Dependencies

The bundle is built from `packaging/requirements-build.lock`: exact versions
with hashes, so nothing unreviewed gets signed. After changing dependencies in
`pyproject.toml`, or to take updates, run this and commit the result:

    uv pip compile pyproject.toml packaging/requirements-build.in --universal \
      --python-version 3.11 --generate-hashes --upgrade \
      -o packaging/requirements-build.lock

## Signing key

GitMgr has its own minisign key (key ID `7C2D117D47733240`). The public key is
in `src/gitmgr/core/update_signing_key.py` and is not secret. The secret key is
not in this repository.

The `publish` job reads two secrets from the `release` environment
(Settings ▸ Environments ▸ release):

| Secret | Value |
|--------|-------|
| `MINISIGN_SECRET_KEY` | the whole minisign secret key file |
| `MINISIGN_PASSWORD` | its password |

Without `MINISIGN_SECRET_KEY` the job fails with an error instead of
publishing an unsigned release.

Check a download by hand:

    minisign -Vm SHA256SUMS -P RWRAMnNHfREtfDZvX00o0papviPzyu1+H4S05OVeILzuQHzHDhQN32/Y
    sha256sum -c SHA256SUMS

### Rotating the key

1. `minisign -G -p gitmgr-release.pub -s gitmgr-release.key` (with a password).
2. Put the new public key line in `update_signing_key.py` and update the key
   ID in the comments, this file and the README.
3. Replace both environment secrets.
4. Release. Copies older than that release only trust the old key: they can
   still check for updates, but have to install the first release signed with
   the new key by hand.
