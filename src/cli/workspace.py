"""Workspace configuration management for UNTANGLE CLI."""

import json
from pathlib import Path
from uuid import uuid4

WORKSPACES_DIR = Path("./workspaces")
CONFIG_FILENAME = "untangle.json"


def get_workspaces_dir() -> Path:
    WORKSPACES_DIR.mkdir(parents=True, exist_ok=True)
    return WORKSPACES_DIR


def create_workspace_config(
    workspace_path: Path,
    repo_source: str,
    workspace_name: str | None = None,
) -> dict:
    """Create and save a workspace configuration file."""
    workspace_id = uuid4().hex[:12]
    name = workspace_name or workspace_path.name

    config = {
        "workspace_id": workspace_id,
        "name": name,
        "repo_source": repo_source,
        "repo_path": str(workspace_path),
        "current_phase": "init",
        "phase_progress": {
            "init": 1.0,
            "analysis": 0.0,
            "planning": 0.0,
            "execution": 0.0,
        },
    }

    config_path = workspace_path / CONFIG_FILENAME
    with open(config_path, "w") as f:
        json.dump(config, f, indent=2)

    return config


def load_workspace_config(workspace_path: Path | None = None) -> dict | None:
    """Load workspace config. Searches workspaces dir if no path given."""
    if workspace_path:
        config_path = workspace_path / CONFIG_FILENAME
        if config_path.exists():
            with open(config_path) as f:
                return json.load(f)
        return None

    # Find most recent workspace
    ws_dir = get_workspaces_dir()
    configs = list(ws_dir.glob(f"*/{CONFIG_FILENAME}"))
    if not configs:
        return None

    # Return most recently modified
    latest = max(configs, key=lambda p: p.stat().st_mtime)
    with open(latest) as f:
        return json.load(f)


def list_workspaces() -> list[dict]:
    """List all workspace configurations."""
    ws_dir = get_workspaces_dir()
    results = []
    for config_path in ws_dir.glob(f"*/{CONFIG_FILENAME}"):
        with open(config_path) as f:
            results.append(json.load(f))
    return results


def update_workspace_config(workspace_id: str, updates: dict) -> dict | None:
    """Update a workspace configuration by ID.

    Args:
        workspace_id: The workspace ID to update
        updates: Dictionary of fields to update

    Returns:
        Updated config or None if not found
    """
    ws_dir = get_workspaces_dir()

    for config_path in ws_dir.glob(f"*/{CONFIG_FILENAME}"):
        with open(config_path) as f:
            config = json.load(f)

        if config.get("workspace_id") == workspace_id:
            # Merge updates
            for key, value in updates.items():
                if isinstance(value, dict) and isinstance(config.get(key), dict):
                    config[key].update(value)
                else:
                    config[key] = value

            # Save
            with open(config_path, "w") as f:
                json.dump(config, f, indent=2)

            return config

    return None


def get_workspace_by_id(workspace_id: str) -> dict | None:
    """Get a workspace configuration by ID."""
    ws_dir = get_workspaces_dir()

    for config_path in ws_dir.glob(f"*/{CONFIG_FILENAME}"):
        with open(config_path) as f:
            config = json.load(f)

        if config.get("workspace_id") == workspace_id:
            return config

    return None
