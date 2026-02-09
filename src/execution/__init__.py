"""Execution environment for UNTANGLE — git, build, and test management."""

from src.execution.git_manager import GitManager
from src.execution.java_runner import (
    BuildResult,
    JavaRunner,
    TestResults,
    detect_java_project,
)

__all__ = [
    "GitManager",
    "JavaRunner",
    "BuildResult",
    "TestResults",
    "detect_java_project",
]
