"""DAG lane-assignment algorithm for commit history visualization.

Assigns horizontal lane positions to commits so they can be drawn as
a branching graph in the history view. Uses a streaming algorithm that
processes commits in topological order (newest first).
"""

from __future__ import annotations

from gitmgr.core.datatypes import CommitInfo, GraphNode, RefLabel


class GraphBuilder:
    """Builds lane assignments for commit graph visualization."""

    def build_graph(
        self,
        commits: list[CommitInfo],
        ref_map: dict[str, list[RefLabel]] | None = None,
    ) -> list[GraphNode]:
        """Assign lane positions to each commit.

        Args:
            commits: List of commits in time-descending order (newest first).

        Returns:
            List of GraphNode with lane assignments, same order as input.

        Algorithm:
            Maintain a list of "active lanes", where each lane tracks a
            commit OID it's waiting for. Process commits top-to-bottom:

            1. Find which lane this commit occupies (the lane waiting for it).
               If no lane is waiting, allocate a new one.
            2. Record the column for this commit.
            3. For the first parent, keep the same lane (straight line down).
            4. For additional parents (merges), allocate or find lanes.
            5. If a lane is no longer needed, free it.

        Lane allocation prefers slots adjacent to the current node's
        column to minimize visual crossings.
        """
        if not commits:
            return []

        # active_lanes[i] = OID that lane i is waiting for, or None if free
        active_lanes: list[str | None] = []
        nodes: list[GraphNode] = []

        for commit in commits:
            oid = commit.oid

            # Snapshot incoming lanes (active before processing this commit)
            incoming = tuple(
                i for i, v in enumerate(active_lanes) if v is not None
            )

            # Find the lane this commit should go in
            col = self._find_lane(active_lanes, oid)
            if col == -1:
                col = self._allocate_lane_near(active_lanes, 0)
            active_lanes[col] = None  # This commit is now placed

            # Determine parent columns
            parent_columns = []
            for i, parent_oid in enumerate(commit.parent_oids):
                if i == 0:
                    # First parent: continues in the same lane
                    active_lanes[col] = parent_oid
                    parent_columns.append(col)
                else:
                    # Merge parent: find existing lane or allocate near node
                    pcol = self._find_lane(active_lanes, parent_oid)
                    if pcol == -1:
                        pcol = self._allocate_lane_near(active_lanes, col)
                        active_lanes[pcol] = parent_oid
                    parent_columns.append(pcol)

            # If this commit has no parents and its lane is empty, free it
            if not commit.parent_oids:
                active_lanes[col] = None

            # Snapshot outgoing lanes (active after processing this commit)
            outgoing = tuple(
                i for i, v in enumerate(active_lanes) if v is not None
            )

            labels = ref_map.get(oid, []) if ref_map else []

            nodes.append(
                GraphNode(
                    commit=commit,
                    column=col,
                    parent_columns=parent_columns,
                    incoming_lanes=incoming,
                    outgoing_lanes=outgoing,
                    ref_labels=labels,
                )
            )

            # Compact: only remove trailing None entries to keep lane pool tight
            while active_lanes and active_lanes[-1] is None:
                active_lanes.pop()

        return nodes

    def _find_lane(self, lanes: list[str | None], oid: str) -> int:
        """Find the lane waiting for the given OID. Returns -1 if not found."""
        for i, lane_oid in enumerate(lanes):
            if lane_oid == oid:
                return i
        return -1

    def _allocate_lane_near(self, lanes: list[str | None], target: int) -> int:
        """Allocate a free lane, preferring slots closest to target column.

        This minimizes visual line crossings by keeping related branches
        close together in the graph.
        """
        free = [i for i, v in enumerate(lanes) if v is None]
        if free:
            # Pick the free slot closest to the target column
            return min(free, key=lambda i: abs(i - target))
        # No free slot — append a new one
        lanes.append(None)
        return len(lanes) - 1
