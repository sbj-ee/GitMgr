"""Git Flow workflow operations."""

from __future__ import annotations

import pygit2
from loguru import logger

from gitmgr.core.branch_ops import BranchEngine
from gitmgr.core.exceptions import BranchError, GitFlowError
from gitmgr.core.merge_ops import MergeEngine


_DEFAULT_CONFIG = {
    "branch.master": "main",
    "branch.develop": "develop",
    "prefix.feature": "feature/",
    "prefix.release": "release/",
    "prefix.hotfix": "hotfix/",
}


class GitFlowEngine:
    """Implements the Git Flow branching model.

    Reads/writes gitflow.* config keys to persist prefixes.
    Uses BranchEngine and MergeEngine for branch/merge operations.
    """

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo
        self._branch = BranchEngine(repo)
        self._merge = MergeEngine(repo)

    def is_initialized(self) -> bool:
        """Check if Git Flow is initialized in this repo."""
        try:
            self._repo.config["gitflow.branch.develop"]
            return True
        except KeyError:
            return False

    def get_config(self) -> dict[str, str]:
        """Return current Git Flow configuration."""
        result = {}
        for key, default in _DEFAULT_CONFIG.items():
            config_key = f"gitflow.{key}"
            try:
                result[key] = str(self._repo.config[config_key])
            except KeyError:
                result[key] = default
        return result

    def initialize(
        self,
        main: str = "main",
        develop: str = "develop",
        feature_prefix: str = "feature/",
        release_prefix: str = "release/",
        hotfix_prefix: str = "hotfix/",
    ) -> None:
        """Initialize Git Flow configuration.

        Creates the develop branch if it doesn't exist.
        """
        config = self._repo.config
        config["gitflow.branch.master"] = main
        config["gitflow.branch.develop"] = develop
        config["gitflow.prefix.feature"] = feature_prefix
        config["gitflow.prefix.release"] = release_prefix
        config["gitflow.prefix.hotfix"] = hotfix_prefix

        # Create develop branch from main if it doesn't exist
        if develop not in self._repo.branches.local:
            main_branch = self._repo.branches.get(main)
            if main_branch is None:
                raise GitFlowError(
                    f"Main branch '{main}' does not exist"
                )
            self._branch.create_branch(develop, str(main_branch.target))
            logger.info("Created develop branch from {}", main)

        logger.info("Initialized Git Flow (main={}, develop={})", main, develop)

    def _get_prefix(self, kind: str) -> str:
        """Get the prefix for a branch type."""
        config_key = f"gitflow.prefix.{kind}"
        try:
            return str(self._repo.config[config_key])
        except KeyError:
            return _DEFAULT_CONFIG.get(f"prefix.{kind}", f"{kind}/")

    def _get_branch(self, kind: str) -> str:
        """Get the configured branch name (master/develop)."""
        config_key = f"gitflow.branch.{kind}"
        try:
            return str(self._repo.config[config_key])
        except KeyError:
            return _DEFAULT_CONFIG.get(f"branch.{kind}", kind)

    def start_feature(self, name: str) -> str:
        """Create a feature branch from develop and check it out.

        Returns the full branch name.
        """
        if not self.is_initialized():
            raise GitFlowError("Git Flow is not initialized")

        develop = self._get_branch("develop")
        prefix = self._get_prefix("feature")
        branch_name = f"{prefix}{name}"

        develop_ref = self._repo.branches.get(develop)
        if develop_ref is None:
            raise GitFlowError(f"Develop branch '{develop}' not found")

        self._branch.create_branch(branch_name, str(develop_ref.target))
        self._branch.checkout_branch(branch_name)
        logger.info("Started feature: {}", branch_name)
        return branch_name

    def finish_feature(self, name: str) -> dict:
        """Merge feature branch into develop and delete it.

        Returns merge result dict.
        """
        if not self.is_initialized():
            raise GitFlowError("Git Flow is not initialized")

        develop = self._get_branch("develop")
        prefix = self._get_prefix("feature")
        branch_name = f"{prefix}{name}"

        if branch_name not in self._repo.branches.local:
            raise GitFlowError(f"Feature branch '{branch_name}' not found")

        self._branch.checkout_branch(develop)
        result = self._merge.merge_branch(branch_name)

        if result["result"] == "conflicts":
            raise GitFlowError(
                f"Merge conflicts finishing feature '{name}'. "
                "Resolve conflicts and complete manually."
            )

        self._branch.delete_branch(branch_name)
        logger.info("Finished feature: {}", branch_name)
        return result

    def start_release(self, version: str) -> str:
        """Create a release branch from develop and check it out.

        Returns the full branch name.
        """
        if not self.is_initialized():
            raise GitFlowError("Git Flow is not initialized")

        develop = self._get_branch("develop")
        prefix = self._get_prefix("release")
        branch_name = f"{prefix}{version}"

        develop_ref = self._repo.branches.get(develop)
        if develop_ref is None:
            raise GitFlowError(f"Develop branch '{develop}' not found")

        self._branch.create_branch(branch_name, str(develop_ref.target))
        self._branch.checkout_branch(branch_name)
        logger.info("Started release: {}", branch_name)
        return branch_name

    def finish_release(self, version: str) -> dict:
        """Merge release into main and develop, tag, delete branch.

        Returns dict with merge results and tag name.
        """
        if not self.is_initialized():
            raise GitFlowError("Git Flow is not initialized")

        main = self._get_branch("master")
        develop = self._get_branch("develop")
        prefix = self._get_prefix("release")
        branch_name = f"{prefix}{version}"

        if branch_name not in self._repo.branches.local:
            raise GitFlowError(f"Release branch '{branch_name}' not found")

        # Merge into main
        self._branch.checkout_branch(main)
        result_main = self._merge.merge_branch(branch_name)
        if result_main["result"] == "conflicts":
            raise GitFlowError(
                f"Merge conflicts merging release into '{main}'. "
                "Resolve conflicts and complete manually."
            )

        # Tag on main
        tag_name = f"v{version}"
        head_commit = self._repo.head.peel(pygit2.Commit)
        sig = self._repo.default_signature
        self._repo.create_tag(
            tag_name, head_commit.id, pygit2.GIT_OBJECT_COMMIT,
            sig, f"Release {version}",
        )
        logger.info("Tagged release: {}", tag_name)

        # Merge into develop
        self._branch.checkout_branch(develop)
        result_dev = self._merge.merge_branch(branch_name)
        if result_dev["result"] == "conflicts":
            raise GitFlowError(
                f"Merge conflicts merging release into '{develop}'. "
                "Resolve conflicts and complete manually."
            )

        self._branch.delete_branch(branch_name)
        logger.info("Finished release: {}", branch_name)
        return {
            "main_merge": result_main["result"],
            "develop_merge": result_dev["result"],
            "tag": tag_name,
        }

    def start_hotfix(self, name: str) -> str:
        """Create a hotfix branch from main and check it out.

        Returns the full branch name.
        """
        if not self.is_initialized():
            raise GitFlowError("Git Flow is not initialized")

        main = self._get_branch("master")
        prefix = self._get_prefix("hotfix")
        branch_name = f"{prefix}{name}"

        main_ref = self._repo.branches.get(main)
        if main_ref is None:
            raise GitFlowError(f"Main branch '{main}' not found")

        self._branch.create_branch(branch_name, str(main_ref.target))
        self._branch.checkout_branch(branch_name)
        logger.info("Started hotfix: {}", branch_name)
        return branch_name

    def finish_hotfix(self, name: str) -> dict:
        """Merge hotfix into main and develop, tag, delete branch.

        Returns dict with merge results and tag name.
        """
        if not self.is_initialized():
            raise GitFlowError("Git Flow is not initialized")

        main = self._get_branch("master")
        develop = self._get_branch("develop")
        prefix = self._get_prefix("hotfix")
        branch_name = f"{prefix}{name}"

        if branch_name not in self._repo.branches.local:
            raise GitFlowError(f"Hotfix branch '{branch_name}' not found")

        # Merge into main
        self._branch.checkout_branch(main)
        result_main = self._merge.merge_branch(branch_name)
        if result_main["result"] == "conflicts":
            raise GitFlowError(
                f"Merge conflicts merging hotfix into '{main}'. "
                "Resolve conflicts and complete manually."
            )

        # Tag on main
        tag_name = name
        head_commit = self._repo.head.peel(pygit2.Commit)
        sig = self._repo.default_signature
        self._repo.create_tag(
            tag_name, head_commit.id, pygit2.GIT_OBJECT_COMMIT,
            sig, f"Hotfix {name}",
        )
        logger.info("Tagged hotfix: {}", tag_name)

        # Merge into develop
        self._branch.checkout_branch(develop)
        result_dev = self._merge.merge_branch(branch_name)
        if result_dev["result"] == "conflicts":
            raise GitFlowError(
                f"Merge conflicts merging hotfix into '{develop}'. "
                "Resolve conflicts and complete manually."
            )

        self._branch.delete_branch(branch_name)
        logger.info("Finished hotfix: {}", branch_name)
        return {
            "main_merge": result_main["result"],
            "develop_merge": result_dev["result"],
            "tag": tag_name,
        }
