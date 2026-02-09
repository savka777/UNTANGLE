"""Code tools for UNTANGLE agents — read, write, search, and navigate code."""

import re
from pathlib import Path

from langchain_core.tools import tool

from src.logging.logger import Logger

# Shared logger for file event publishing
_tool_logger = Logger(name="tools")


def _safe_path(workspace_path: str, relative_path: str) -> Path:
    """Resolve a relative path within the workspace, blocking traversal."""
    base = Path(workspace_path).resolve()
    target = (base / relative_path).resolve()
    if not str(target).startswith(str(base)):
        raise ValueError(f"Path traversal blocked: {relative_path}")
    return target


@tool
def read_file(workspace_path: str, file_path: str) -> str:
    """Read a file's contents from the workspace. Returns numbered lines or an error message."""
    try:
        target = _safe_path(workspace_path, file_path)
        if not target.exists():
            return f"Error: File not found: {file_path}"
        if not target.is_file():
            return f"Error: Not a file: {file_path}"

        # Check for binary
        try:
            content = target.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return f"Binary file, cannot display: {file_path}"

        lines = content.splitlines()
        numbered = [f"{i + 1:4d} | {line}" for i, line in enumerate(lines)]

        # Emit file read event for web observatory
        _tool_logger.log_file_read(path=file_path, lines=len(lines))

        return "\n".join(numbered)
    except ValueError as e:
        return f"Error: {e}"
    except Exception as e:
        return f"Error reading {file_path}: {e}"


@tool
def write_file(workspace_path: str, file_path: str, content: str) -> str:
    """Write content to a file in the workspace. Creates parent directories if needed."""
    try:
        target = _safe_path(workspace_path, file_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

        # Emit file write event for web observatory
        lines_written = len(content.splitlines())
        _tool_logger.log_file_write(path=file_path, action="write", lines_changed=lines_written)

        return f"Wrote {len(content)} bytes to {file_path}"
    except ValueError as e:
        return f"Error: {e}"
    except Exception as e:
        return f"Error writing {file_path}: {e}"


@tool
def apply_diff(workspace_path: str, file_path: str, original: str, replacement: str) -> str:
    """Find and replace a string in a file. The original must appear exactly once."""
    try:
        target = _safe_path(workspace_path, file_path)
        if not target.exists():
            return f"Error: File not found: {file_path}"

        content = target.read_text(encoding="utf-8")
        count = content.count(original)

        if count == 0:
            return f"Error: Original string not found in {file_path}"
        if count > 1:
            return f"Error: Original string found {count} times in {file_path} — must be unique"

        new_content = content.replace(original, replacement, 1)
        target.write_text(new_content, encoding="utf-8")

        # Emit file write event for web observatory
        lines_changed = abs(len(replacement.splitlines()) - len(original.splitlines())) or 1
        _tool_logger.log_file_write(path=file_path, action="diff", lines_changed=lines_changed)

        return f"Applied diff to {file_path} (replaced {len(original)} chars with {len(replacement)} chars)"
    except ValueError as e:
        return f"Error: {e}"
    except Exception as e:
        return f"Error applying diff to {file_path}: {e}"


@tool
def search_code(workspace_path: str, pattern: str, file_glob: str = "**/*.rb") -> str:
    """Search for a regex pattern across files matching a glob. Returns file:line:content matches (max 50)."""
    try:
        base = Path(workspace_path).resolve()
        if not base.exists():
            return f"Error: Workspace not found: {workspace_path}"

        regex = re.compile(pattern)
        matches: list[str] = []
        files_searched = 0

        for path in sorted(base.glob(file_glob)):
            if not path.is_file():
                continue
            # Skip hidden dirs and common vendored dirs
            rel = path.relative_to(base)
            parts = rel.parts
            if any(p.startswith(".") or p in ("node_modules", "vendor", "tmp") for p in parts):
                continue

            files_searched += 1
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, PermissionError):
                continue

            for lineno, line in enumerate(text.splitlines(), start=1):
                if regex.search(line):
                    matches.append(f"{rel}:{lineno}: {line.rstrip()}")
                    if len(matches) >= 50:
                        return (
                            f"Found {len(matches)}+ matches across {files_searched} files "
                            f"(capped at 50):\n" + "\n".join(matches)
                        )

        if not matches:
            return f"No matches for pattern '{pattern}' in {files_searched} files matching '{file_glob}'"
        return f"Found {len(matches)} matches across {files_searched} files:\n" + "\n".join(matches)
    except re.error as e:
        return f"Error: Invalid regex pattern: {e}"
    except Exception as e:
        return f"Error searching: {e}"


# Directories to exclude from tree views
_EXCLUDED_DIRS = frozenset({
    ".git", "node_modules", "vendor", "tmp", ".bundle",
    "__pycache__", ".venv", "venv", "log", "coverage",
})


@tool
def get_file_structure(workspace_path: str, directory: str = ".", max_depth: int = 4) -> str:
    """Show directory tree structure of the workspace. Excludes common non-essential dirs."""
    try:
        base = Path(workspace_path).resolve()
        root = _safe_path(workspace_path, directory)
        if not root.exists() or not root.is_dir():
            return f"Error: Directory not found: {directory}"

        lines: list[str] = []
        # Print root header
        try:
            root_children = sorted(root.iterdir())
        except PermissionError:
            return f"{root.name}/ [permission denied]"
        root_visible = [
            c for c in root_children
            if c.is_file() or (c.is_dir() and c.name not in _EXCLUDED_DIRS)
        ]
        file_ct = sum(1 for c in root_visible if c.is_file())
        dir_ct = sum(1 for c in root_visible if c.is_dir())
        lines.append(f"{root.name}/ ({file_ct} files, {dir_ct} dirs)")
        _build_tree(root, base, lines, prefix="", depth=0, max_depth=max_depth)
        return "\n".join(lines) if lines else "Empty directory"
    except ValueError as e:
        return f"Error: {e}"
    except Exception as e:
        return f"Error: {e}"


def _build_tree(
    path: Path, base: Path, lines: list[str],
    prefix: str, depth: int, max_depth: int,
) -> None:
    """Recursively build a tree string. Called after the directory header is already printed."""
    try:
        children = sorted(path.iterdir())
    except PermissionError:
        lines.append(f"{prefix}[permission denied]")
        return

    visible = [
        c for c in children
        if c.is_file() or (c.is_dir() and c.name not in _EXCLUDED_DIRS)
    ]

    for i, child in enumerate(visible):
        is_last = i == len(visible) - 1
        connector = "└── " if is_last else "├── "
        extension = "    " if is_last else "│   "

        if child.is_dir():
            # Count children for the summary
            try:
                grandchildren = sorted(child.iterdir())
            except PermissionError:
                grandchildren = []
            gc_visible = [
                c for c in grandchildren
                if c.is_file() or (c.is_dir() and c.name not in _EXCLUDED_DIRS)
            ]
            file_ct = sum(1 for c in gc_visible if c.is_file())
            dir_ct = sum(1 for c in gc_visible if c.is_dir())
            lines.append(f"{prefix}{connector}{child.name}/ ({file_ct} files, {dir_ct} dirs)")
            if depth + 1 < max_depth:
                _build_tree(child, base, lines, prefix + extension, depth + 1, max_depth)
            elif gc_visible:
                lines.append(f"{prefix}{extension}...")
        else:
            lines.append(f"{prefix}{connector}{child.name}")
