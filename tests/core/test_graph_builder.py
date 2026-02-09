"""Tests for GraphBuilder."""

import datetime

import pytest

from gitmgr.core.datatypes import CommitInfo, GraphNode, RefLabel, RefType
from gitmgr.core.graph_builder import GraphBuilder


def _make_commit(oid, summary="msg", parent_oids=None):
    """Helper to create a minimal CommitInfo for testing."""
    return CommitInfo(
        oid=oid,
        short_oid=oid[:7],
        message=summary,
        summary=summary,
        author_name="Test",
        author_email="test@test.com",
        author_date=datetime.datetime.now(),
        committer_name="Test",
        committer_email="test@test.com",
        committer_date=datetime.datetime.now(),
        parent_oids=parent_oids or [],
    )


class TestGraphBuilder:
    def test_empty_commits(self):
        builder = GraphBuilder()
        nodes = builder.build_graph([])
        assert nodes == []

    def test_single_commit(self):
        commits = [_make_commit("aaa")]
        builder = GraphBuilder()
        nodes = builder.build_graph(commits)

        assert len(nodes) == 1
        assert nodes[0].column == 0
        assert nodes[0].parent_columns == []

    def test_linear_history(self):
        """A -> B -> C (linear, all in lane 0)."""
        commits = [
            _make_commit("ccc", "C", parent_oids=["bbb"]),
            _make_commit("bbb", "B", parent_oids=["aaa"]),
            _make_commit("aaa", "A"),
        ]
        builder = GraphBuilder()
        nodes = builder.build_graph(commits)

        assert len(nodes) == 3
        # All should be in lane 0
        assert nodes[0].column == 0
        assert nodes[1].column == 0
        assert nodes[2].column == 0

    def test_branch_creates_new_lane(self):
        """Two branches diverging from a common parent.

        d (main) -> b -> a
        c (feat) -> b -> a

        Commits in time order: d, c, b, a
        d has parent b, c has parent b
        """
        commits = [
            _make_commit("ddd", "D", parent_oids=["bbb"]),
            _make_commit("ccc", "C", parent_oids=["bbb"]),
            _make_commit("bbb", "B", parent_oids=["aaa"]),
            _make_commit("aaa", "A"),
        ]
        builder = GraphBuilder()
        nodes = builder.build_graph(commits)

        # D should be in lane 0
        assert nodes[0].column == 0
        # C should be in a different lane (1) since lane 0 is occupied by D's parent
        assert nodes[1].column == 1
        # B should be in lane 0 (first parent of D)
        assert nodes[2].column == 0

    def test_merge_commit(self):
        """Merge commit with two parents.

        M -> (P1, P2)
        P1 -> A
        P2 -> A
        A
        """
        commits = [
            _make_commit("mmm", "Merge", parent_oids=["p11", "p22"]),
            _make_commit("p11", "P1", parent_oids=["aaa"]),
            _make_commit("p22", "P2", parent_oids=["aaa"]),
            _make_commit("aaa", "A"),
        ]
        builder = GraphBuilder()
        nodes = builder.build_graph(commits)

        # Merge should be in lane 0
        assert nodes[0].column == 0
        # Should have two parent columns
        assert len(nodes[0].parent_columns) == 2
        # First parent stays in same lane
        assert nodes[0].parent_columns[0] == 0

    def test_graph_nodes_have_correct_commits(self):
        commits = [
            _make_commit("bbb", "B", parent_oids=["aaa"]),
            _make_commit("aaa", "A"),
        ]
        builder = GraphBuilder()
        nodes = builder.build_graph(commits)

        assert nodes[0].commit.oid == "bbb"
        assert nodes[1].commit.oid == "aaa"

    def test_ref_labels_default_empty(self):
        commits = [_make_commit("aaa")]
        builder = GraphBuilder()
        nodes = builder.build_graph(commits)
        assert nodes[0].ref_labels == []

    def test_ref_labels_from_ref_map(self):
        commits = [
            _make_commit("bbb", "B", parent_oids=["aaa"]),
            _make_commit("aaa", "A"),
        ]
        ref_map = {
            "bbb": [
                RefLabel("main", RefType.LOCAL_BRANCH, is_head=True),
                RefLabel("v1.0", RefType.TAG),
            ],
        }
        builder = GraphBuilder()
        nodes = builder.build_graph(commits, ref_map=ref_map)

        assert len(nodes[0].ref_labels) == 2
        assert nodes[0].ref_labels[0].name == "main"
        assert nodes[0].ref_labels[0].is_head is True
        assert nodes[0].ref_labels[1].name == "v1.0"
        assert nodes[0].ref_labels[1].ref_type == RefType.TAG
        # Commit without labels
        assert nodes[1].ref_labels == []

    def test_ref_map_none_same_as_no_labels(self):
        commits = [_make_commit("aaa")]
        builder = GraphBuilder()
        nodes_no_map = builder.build_graph(commits)
        nodes_none = builder.build_graph(commits, ref_map=None)
        assert nodes_no_map[0].ref_labels == nodes_none[0].ref_labels == []
