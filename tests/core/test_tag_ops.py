"""Tests for TagEngine."""

import pygit2
import pytest

from gitmgr.core.tag_ops import TagEngine, TagError


class TestCreateLightweight:
    def test_create_lightweight_tag(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = TagEngine(repo)

        oid = engine.create_lightweight("v1.0")
        assert oid is not None

        # Verify tag exists
        ref = repo.references.get("refs/tags/v1.0")
        assert ref is not None

    def test_create_lightweight_at_oid(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = TagEngine(repo)

        head_oid = str(repo.head.target)
        oid = engine.create_lightweight("v1.0", target_oid=head_oid)
        assert oid == head_oid

    def test_create_duplicate_tag_raises(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = TagEngine(repo)

        engine.create_lightweight("v1.0")
        with pytest.raises(TagError, match="already exists"):
            engine.create_lightweight("v1.0")


class TestCreateAnnotated:
    def test_create_annotated_tag(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = TagEngine(repo)

        oid = engine.create_annotated("v2.0", "Release 2.0")
        assert oid is not None

        # Verify tag exists
        ref = repo.references.get("refs/tags/v2.0")
        assert ref is not None

    def test_create_annotated_duplicate_raises(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = TagEngine(repo)

        engine.create_annotated("v2.0", "Release 2.0")
        with pytest.raises(TagError, match="already exists"):
            engine.create_annotated("v2.0", "Again")


class TestDeleteTag:
    def test_delete_tag(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = TagEngine(repo)

        engine.create_lightweight("v1.0")
        engine.delete("v1.0")

        ref = repo.references.get("refs/tags/v1.0")
        assert ref is None

    def test_delete_nonexistent_tag_raises(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = TagEngine(repo)

        with pytest.raises(TagError, match="not found"):
            engine.delete("nonexistent")
