"""Checkpoint manager for UNTANGLE using LangGraph's SQLite saver."""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Generator

from langgraph.checkpoint.sqlite import SqliteSaver

_DEFAULT_CHECKPOINT_DIR = os.getenv("CHECKPOINT_DIR", "./checkpoints")


class CheckpointManager:
    """Manages LangGraph checkpoints with workspace-based thread IDs.

    SqliteSaver.from_conn_string() returns a context manager,
    so we provide a helper to use it properly.
    """

    def __init__(self, checkpoint_dir: str | None = None) -> None:
        self.checkpoint_dir = Path(checkpoint_dir or _DEFAULT_CHECKPOINT_DIR)
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        self._db_path = self.checkpoint_dir / "state.db"

    @property
    def db_path(self) -> str:
        return str(self._db_path)

    @contextmanager
    def saver(self) -> Generator[SqliteSaver, None, None]:
        """Context manager that yields an initialized SqliteSaver."""
        with SqliteSaver.from_conn_string(self.db_path) as s:
            yield s

    def get_thread_config(self, workspace_id: str) -> dict[str, Any]:
        """Get a LangGraph config dict for a given workspace."""
        return {"configurable": {"thread_id": workspace_id}}

    def get_last_state(self, workspace_id: str) -> dict[str, Any] | None:
        """Retrieve the most recent checkpoint state for a workspace.

        Returns None if no checkpoint exists.
        """
        config = self.get_thread_config(workspace_id)
        try:
            with self.saver() as s:
                checkpoint = s.get(config)
                if checkpoint:
                    return checkpoint.get("channel_values", {})
        except Exception:
            return None
        return None

    def has_checkpoint(self, workspace_id: str) -> bool:
        """Check if a checkpoint exists for a workspace."""
        return self.get_last_state(workspace_id) is not None

    def clear_checkpoints(self, workspace_id: str) -> None:
        """Clear all checkpoints for a workspace."""
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute(
                "DELETE FROM checkpoints WHERE thread_id = ?", (workspace_id,)
            )
            conn.commit()
        except sqlite3.OperationalError:
            pass
        finally:
            conn.close()

    def clear_all(self) -> None:
        """Clear all checkpoints (reset everything)."""
        if self._db_path.exists():
            self._db_path.unlink()

    def list_workspaces(self) -> list[str]:
        """List all workspace IDs that have checkpoints."""
        if not self._db_path.exists():
            return []

        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.execute("SELECT DISTINCT thread_id FROM checkpoints")
            return [row[0] for row in cursor.fetchall()]
        except sqlite3.OperationalError:
            return []
        finally:
            conn.close()
