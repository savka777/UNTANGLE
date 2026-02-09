"""Git tools for UNTANGLE agents — commit, rollback, status, diff."""

from langchain_core.tools import tool

from src.execution.git_manager import GitManager


@tool
def git_commit(workspace_path: str, message: str) -> str:
    """Stage all changes and create a git checkpoint commit. Returns the commit hash."""
    try:
        gm = GitManager(workspace_path)
        commit_hash = gm.create_checkpoint(message)
        return f"Committed: {commit_hash[:8]} — {message}"
    except Exception as e:
        return f"Error committing: {e}"


@tool
def git_rollback(workspace_path: str, target: str) -> str:
    """Rollback the workspace to a commit hash or savepoint name. WARNING: discards uncommitted changes."""
    try:
        gm = GitManager(workspace_path)
        gm.rollback_to(target)
        new_head = gm.get_current_commit()
        return f"Rolled back to {target}. HEAD is now {new_head[:8]}"
    except Exception as e:
        return f"Error rolling back: {e}"


@tool
def git_status(workspace_path: str) -> str:
    """Get the current git status: branch, commit, dirty state, and changed files."""
    try:
        gm = GitManager(workspace_path)
        branch = gm.get_current_branch()
        commit = gm.get_current_commit()
        dirty = gm.is_dirty()
        changed = gm.get_changed_files() if dirty else []

        lines = [
            f"Branch: {branch}",
            f"Commit: {commit[:8]}",
            f"Dirty:  {dirty}",
        ]
        if changed:
            lines.append(f"Changed files ({len(changed)}):")
            for f in sorted(changed):
                lines.append(f"  - {f}")
        return "\n".join(lines)
    except Exception as e:
        return f"Error getting status: {e}"


@tool
def git_diff(workspace_path: str, commit: str = "HEAD") -> str:
    """Get the diff between a commit and the current HEAD."""
    try:
        gm = GitManager(workspace_path)
        diff = gm.get_diff_since(commit)
        if not diff:
            return "No diff (no changes since the specified commit)"
        # Truncate very long diffs
        if len(diff) > 10000:
            return diff[:10000] + f"\n\n... truncated ({len(diff)} total chars)"
        return diff
    except Exception as e:
        return f"Error getting diff: {e}"
