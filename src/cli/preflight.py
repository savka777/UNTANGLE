"""Preflight checks before marathon execution."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import typer
from rich.console import Console

console = Console()


def run_preflight_checks(sandbox: bool, workspace_path: str) -> bool:
    """Run prerequisite checks before starting the marathon.

    Returns True if all checks pass (or user chose to continue), False to abort.
    """
    ok = True

    # 1. Git
    if not shutil.which("git"):
        console.print("[red]Preflight FAIL: git is not installed or not on PATH.[/red]")
        return False

    ws = Path(workspace_path)
    if not (ws / ".git").is_dir():
        console.print(f"[red]Preflight FAIL: {workspace_path} is not a git repository.[/red]")
        return False

    # 2. API key
    if not (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")):
        console.print("[red]Preflight FAIL: Neither GOOGLE_API_KEY nor GEMINI_API_KEY is set.[/red]")
        return False

    # 3. Docker (if sandbox mode)
    if sandbox:
        docker_ok = _check_docker()
        if not docker_ok:
            console.print(
                "\n[yellow]Docker is required for sandbox mode but is not available.[/yellow]"
            )
            choice = typer.prompt(
                "Choose: [1] Continue with --no-sandbox (local tools) / [2] Abort",
                default="1",
            ).strip()
            if choice == "2":
                console.print("[red]Aborted.[/red]")
                return False
            # User chose to continue without sandbox — caller should flip the flag
            console.print("[yellow]Continuing without sandbox (local tools).[/yellow]")
            # Signal to caller: we return True but set an env hint
            os.environ["_UNTANGLE_NO_SANDBOX"] = "1"

    # 4. Java toolchain (if no sandbox — tests run locally)
    if not sandbox or os.getenv("_UNTANGLE_NO_SANDBOX"):
        _check_java_toolchain()

    console.print("[green]Preflight checks passed.[/green]")
    return True


def _check_docker() -> bool:
    """Return True if Docker daemon is reachable."""
    try:
        result = subprocess.run(
            ["docker", "version", "--format", "{{.Server.Version}}"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _check_java_toolchain() -> None:
    """Warn (but don't fail) if mvn/gradle are missing when running locally."""
    has_mvn = shutil.which("mvn") is not None
    has_gradle = shutil.which("gradle") is not None
    if not has_mvn and not has_gradle:
        console.print(
            "[yellow]Warning: Neither Maven nor Gradle found on PATH. "
            "Local test execution may fail for Java projects.[/yellow]"
        )
