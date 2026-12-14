"""Compatibility helpers for pygit2 API changes.

pygit2 1.14 moved the libgit2 constants into ``pygit2.enums`` (IntEnum /
IntFlag members). Newer releases dropped some of the old module-level
``pygit2.GIT_*`` aliases (for example ``GIT_REPOSITORY_STATE_*``, removed
in 1.2x), which crashed GitMgr at import time. Resolve those constants here
so the rest of the code works on both old and new pygit2.
"""

from __future__ import annotations

import pygit2

try:  # pygit2 >= 1.14
    from pygit2.enums import RepositoryState as _PygitRepositoryState
except ImportError:  # pragma: no cover - very old pygit2
    _PygitRepositoryState = None


def repository_state(name: str) -> int:
    """Return the integer value of a libgit2 repository state.

    Args:
        name: Member name without prefix, e.g. ``"NONE"`` or ``"MERGE"``.
    """
    if _PygitRepositoryState is not None:
        return int(_PygitRepositoryState[name])
    return int(getattr(pygit2, f"GIT_REPOSITORY_STATE_{name}"))  # pragma: no cover


REPOSITORY_STATE_NONE = repository_state("NONE")
