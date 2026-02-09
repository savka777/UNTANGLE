"""UNTANGLE agent tools — LangGraph-compatible tools for code manipulation."""

from src.tools.code_tools import (
    apply_diff,
    get_file_structure,
    read_file,
    search_code,
    write_file,
)
from src.tools.git_tools import git_commit, git_diff, git_rollback, git_status
from src.tools.research_tools import (
    lookup_documentation,
    research_topic,
    search_best_practices,
)
from src.tools.test_tools import run_tests
from src.tools.test_tools import compile_java, detect_project, run_tests


def get_all_tools() -> list:
    """Return all tools as a list, ready for ToolNode(tools) or agent.bind_tools(tools)."""
    return [
        # Code tools
        read_file,
        write_file,
        apply_diff,
        search_code,
        get_file_structure,
        # Git tools
        git_commit,
        git_rollback,
        git_status,
        git_diff,
        # Test tools
        run_tests,
        # Research tools
        research_topic,
        lookup_documentation,
        search_best_practices,
        compile_java,
        detect_project,
    ]


__all__ = [
    "get_all_tools",
    "read_file",
    "write_file",
    "apply_diff",
    "search_code",
    "get_file_structure",
    "git_commit",
    "git_rollback",
    "git_status",
    "git_diff",
    "run_tests",
    "research_topic",
    "lookup_documentation",
    "search_best_practices",
    "compile_java",
    "detect_project",
]
