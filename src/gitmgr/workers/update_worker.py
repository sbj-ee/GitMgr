"""Background workers for Help ▸ Check for Updates."""

from __future__ import annotations

from pathlib import Path

from gitmgr.core import update_fetch, update_install
from gitmgr.core.update import ReleaseInfo
from gitmgr.workers.base_worker import BaseWorker


class UpdateCheckWorker(BaseWorker):
    """Fetch the latest release. finished(dict(release=, transport=))."""

    def __init__(self, transports):
        super().__init__()
        self._transports = transports

    def _execute(self):
        release, transport = update_fetch.fetch_latest_release(self._transports)
        return {"release": release, "transport": transport}


class UpdateInstallWorker(BaseWorker):
    """Download, verify and install a release.

    progress(received KiB, total KiB or -1) and message(asset name) while
    downloading; finished(dict(executable=Path)) once the new bundle is in
    place. error(message, traceback) on any failure (nothing installed).
    """

    def __init__(self, release: ReleaseInfo, transport, download_dir: Path,
                 install_dir: Path):
        super().__init__()
        self._release = release
        self._transport = transport
        self._dir = Path(download_dir)
        self._install_dir = Path(install_dir)
        self._installing = False

    def cancel(self):
        # Once the verified bundle is being swapped in, finish the job so
        # the result (and the restart) isn't lost.
        if not self._installing:
            super().cancel()

    def _progress(self, name: str, received: int, total: int):
        self.signals.message.emit(name)
        self.signals.progress.emit(received // 1024, total // 1024 if total > 0 else -1)

    def _execute(self):
        package, _digest = update_fetch.download_verified_update(
            self._release, self._transport, self._dir,
            progress=self._progress, cancelled=lambda: self._cancelled,
        )
        if self._cancelled:
            raise update_fetch.Cancelled()
        self._installing = True
        exe = update_install.install_portable_bundle(package, self._install_dir)
        return {"executable": exe}
