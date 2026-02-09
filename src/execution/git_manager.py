"""Git operations manager for UNTANGLE workspaces."""

import shutil
from pathlib import Path

from git import Repo
from git.exc import GitCommandError, InvalidGitRepositoryError


class GitManager:
    """Manages git operations for a workspace repository.

    Handles checkpointing, savepoints, and rollbacks during refactoring.
    """

    def __init__(self, repo_path: str) -> None:
        self.repo_path = Path(repo_path)
        self._repo: Repo | None = None

    @property
    def repo(self) -> Repo:
        if self._repo is None:
            self._repo = Repo(self.repo_path)
        return self._repo

    # --- Workspace setup ---

    @classmethod
    def init_workspace(
        cls,
        source: str,
        workspace_dir: str,
    ) -> "GitManager":
        """Initialize a workspace from a repo path or URL.

        If source is a URL, clones it. If a local path, copies it.
        """
        workspace_path = Path(workspace_dir)

        if source.startswith(("http://", "https://", "git@")):
            # Clone from URL
            Repo.clone_from(source, str(workspace_path))
        else:
            # Copy local repo
            source_path = Path(source).resolve()
            if not source_path.exists():
                raise FileNotFoundError(f"Source repo not found: {source}")

            if workspace_path.exists():
                shutil.rmtree(workspace_path)
            shutil.copytree(str(source_path), str(workspace_path))

            # Ensure it's a valid git repo; init if not
            try:
                Repo(workspace_path)
            except InvalidGitRepositoryError:
                Repo.init(workspace_path)

        manager = cls(str(workspace_path))

        # Create initial untangle branch
        try:
            manager.repo.git.checkout("-b", "untangle/refactoring")
        except GitCommandError:
            # Branch may already exist
            try:
                manager.repo.git.checkout("untangle/refactoring")
            except GitCommandError:
                pass  # Stay on current branch

        return manager

    # --- State queries ---

    def get_current_commit(self) -> str:
        """Get the current HEAD commit hash."""
        return self.repo.head.commit.hexsha

    def get_current_branch(self) -> str:
        """Get the current branch name."""
        return self.repo.active_branch.name

    def is_dirty(self) -> bool:
        """Check if the working directory has uncommitted changes."""
        return self.repo.is_dirty(untracked_files=True)

    def get_diff_since(self, commit_hash: str) -> str:
        """Get the diff between a commit and the current HEAD."""
        return self.repo.git.diff(commit_hash, "HEAD")

    def get_staged_diff(self) -> str:
        """Get diff of staged changes (what will be committed)."""
        return self.repo.git.diff("--cached")

    def get_all_diff(self) -> str:
        """Get diff of all changes (staged + unstaged) against HEAD."""
        # First get staged changes
        staged = self.repo.git.diff("--cached")
        # Then get unstaged changes
        unstaged = self.repo.git.diff()
        # Combine them
        parts = []
        if staged:
            parts.append("# === STAGED CHANGES ===\n" + staged)
        if unstaged:
            parts.append("# === UNSTAGED CHANGES ===\n" + unstaged)
        return "\n\n".join(parts) if parts else ""

    def get_changed_files(self) -> list[str]:
        """List files with uncommitted changes."""
        changed = []
        # Modified/staged
        for item in self.repo.index.diff(None):
            changed.append(item.a_path)
        for item in self.repo.index.diff("HEAD"):
            changed.append(item.a_path)
        # Untracked
        changed.extend(self.repo.untracked_files)
        return list(set(changed))

    # --- Checkpoint operations ---

    def create_checkpoint(self, message: str) -> str:
        """Stage all changes and commit as a checkpoint.

        Returns the commit hash.
        """
        self.repo.git.add("-A")
        if not self.repo.is_dirty(index=True):
            return self.get_current_commit()  # Nothing to commit

        self.repo.index.commit(f"[untangle] {message}")
        return self.get_current_commit()

    def create_savepoint(self, name: str) -> str:
        """Create a named tag at the current commit for easy rollback.

        Returns the commit hash.
        """
        commit_hash = self.get_current_commit()
        tag_name = f"untangle-savepoint/{name}"

        # Remove existing tag with same name
        try:
            self.repo.delete_tag(tag_name)
        except GitCommandError:
            pass

        self.repo.create_tag(tag_name, message=f"Savepoint: {name}")
        return commit_hash

    def rollback_to(self, target: str) -> None:
        """Rollback to a commit hash or savepoint name.

        Performs a hard reset - all uncommitted changes are lost.
        """
        # Check if target is a savepoint name
        tag_name = f"untangle-savepoint/{target}"
        try:
            tag = self.repo.tags[tag_name]
            self.repo.git.reset("--hard", tag.commit.hexsha)
            return
        except (IndexError, KeyError):
            pass

        # Treat as commit hash
        self.repo.git.reset("--hard", target)

    def list_savepoints(self) -> dict[str, str]:
        """List all savepoints as {name: commit_hash}."""
        savepoints = {}
        for tag in self.repo.tags:
            if tag.name.startswith("untangle-savepoint/"):
                name = tag.name.removeprefix("untangle-savepoint/")
                savepoints[name] = tag.commit.hexsha
        return savepoints

    def get_log(self, n: int = 20) -> list[dict[str, str]]:
        """Get recent commit log entries."""
        commits = list(self.repo.iter_commits(max_count=n))
        return [
            {
                "hash": c.hexsha[:8],
                "message": c.message.strip(),
                "author": str(c.author),
                "date": c.committed_datetime.isoformat(),
            }
            for c in commits
        ]
