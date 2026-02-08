"""Tag operations: create, delete lightweight and annotated tags."""

from __future__ import annotations

import threading

import pygit2
from loguru import logger

from gitmgr.core.exceptions import GitMgrError


class TagError(GitMgrError):
    """Raised when a tag operation fails."""


class TagEngine:
    """Handles tag creation and deletion."""

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo
        self._lock = threading.Lock()

    def create_lightweight(self, name: str, target_oid: str | None = None) -> str:
        """Create a lightweight tag.

        Args:
            name: Tag name.
            target_oid: OID to tag. Defaults to HEAD.

        Returns:
            OID of the tagged object.

        Raises:
            TagError: If the tag creation fails.
        """
        with self._lock:
            try:
                if target_oid:
                    oid = pygit2.Oid(hex=target_oid)
                else:
                    if self._repo.head_is_unborn:
                        raise TagError("Cannot tag: HEAD is unborn")
                    oid = self._repo.head.target

                self._repo.references.create(f"refs/tags/{name}", oid)
                logger.info("Created lightweight tag: {}", name)
                return str(oid)
            except pygit2.AlreadyExistsError:
                raise TagError(f"Tag '{name}' already exists")
            except pygit2.GitError as exc:
                raise TagError(f"Failed to create tag '{name}': {exc}") from exc

    def create_annotated(
        self,
        name: str,
        message: str,
        target_oid: str | None = None,
    ) -> str:
        """Create an annotated tag.

        Args:
            name: Tag name.
            message: Tag message.
            target_oid: OID to tag. Defaults to HEAD.

        Returns:
            OID of the tag object.

        Raises:
            TagError: If the tag creation fails.
        """
        with self._lock:
            try:
                if target_oid:
                    oid = pygit2.Oid(hex=target_oid)
                else:
                    if self._repo.head_is_unborn:
                        raise TagError("Cannot tag: HEAD is unborn")
                    oid = self._repo.head.target

                tagger = self._repo.default_signature
                tag_oid = self._repo.create_tag(
                    name, oid, pygit2.GIT_OBJECT_COMMIT, tagger, message
                )
                logger.info("Created annotated tag: {}", name)
                return str(tag_oid)
            except pygit2.AlreadyExistsError:
                raise TagError(f"Tag '{name}' already exists")
            except pygit2.GitError as exc:
                raise TagError(f"Failed to create tag '{name}': {exc}") from exc

    def delete(self, name: str) -> None:
        """Delete a tag.

        Args:
            name: Tag name to delete.

        Raises:
            TagError: If the deletion fails.
        """
        with self._lock:
            try:
                ref_name = f"refs/tags/{name}"
                ref = self._repo.references.get(ref_name)
                if ref is None:
                    raise TagError(f"Tag '{name}' not found")
                ref.delete()
                logger.info("Deleted tag: {}", name)
            except pygit2.GitError as exc:
                raise TagError(f"Failed to delete tag '{name}': {exc}") from exc
