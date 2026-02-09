"""Batch processing workflow for multiple repositories.

Enables running UNTANGLE across a dataset of repositories (e.g., FreshBrew)
and aggregating metrics for benchmarking and demos.
"""

import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from src.execution.git_manager import GitManager
from src.execution.java_runner import JavaRunner, detect_java_project
from src.graphs.analysis_graph import run_analysis


@dataclass
class RepoResult:
    """Result of processing a single repository."""

    name: str
    owner: str
    status: str  # "success", "failed", "skipped"
    duration_seconds: float = 0.0
    error: str = ""

    # Analysis results
    files_analyzed: int = 0
    entities_found: int = 0
    smells_found: int = 0

    # Build/test results
    build_success: bool = False
    tests_run: int = 0
    tests_passed: int = 0
    tests_failed: int = 0

    # Metrics
    metrics: dict[str, Any] = field(default_factory=dict)


@dataclass
class BatchResult:
    """Aggregated results from batch processing."""

    total_repos: int = 0
    successful: int = 0
    failed: int = 0
    skipped: int = 0

    total_duration_seconds: float = 0.0
    total_files_analyzed: int = 0
    total_entities: int = 0
    total_smells: int = 0

    repo_results: list[RepoResult] = field(default_factory=list)

    started_at: str = ""
    completed_at: str = ""

    def add_result(self, result: RepoResult) -> None:
        """Add a repo result and update aggregates."""
        self.repo_results.append(result)
        self.total_repos += 1
        self.total_duration_seconds += result.duration_seconds

        if result.status == "success":
            self.successful += 1
            self.total_files_analyzed += result.files_analyzed
            self.total_entities += result.entities_found
            self.total_smells += result.smells_found
        elif result.status == "failed":
            self.failed += 1
        else:
            self.skipped += 1

    def summary(self) -> dict[str, Any]:
        """Return summary dict for reporting."""
        return {
            "total_repos": self.total_repos,
            "successful": self.successful,
            "failed": self.failed,
            "skipped": self.skipped,
            "success_rate": self.successful / self.total_repos if self.total_repos > 0 else 0,
            "total_duration_seconds": self.total_duration_seconds,
            "total_files_analyzed": self.total_files_analyzed,
            "total_entities": self.total_entities,
            "total_smells": self.total_smells,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
        }


def load_dataset(dataset_path: str) -> list[dict[str, Any]]:
    """Load repository dataset from YAML file.

    Args:
        dataset_path: Path to YAML dataset file

    Returns:
        List of repository definitions
    """
    path = Path(dataset_path)
    if not path.exists():
        raise FileNotFoundError(f"Dataset not found: {dataset_path}")

    with open(path) as f:
        data = yaml.safe_load(f)

    # Support both FreshBrew format (list) and UNTANGLE format (repos key)
    if isinstance(data, list):
        return data
    elif isinstance(data, dict) and "repos" in data:
        return data["repos"]
    else:
        raise ValueError(f"Invalid dataset format: expected list or dict with 'repos' key")


def clone_repo(url: str, commit: str, target_dir: str) -> bool:
    """Clone a repository at a specific commit.

    Args:
        url: Git repository URL
        commit: Commit hash to checkout
        target_dir: Directory to clone into

    Returns:
        True if successful
    """
    try:
        # Clone
        subprocess.run(
            ["git", "clone", "--depth", "100", url, target_dir],
            check=True,
            capture_output=True,
            timeout=120,
        )

        # Checkout specific commit
        subprocess.run(
            ["git", "checkout", commit],
            cwd=target_dir,
            check=True,
            capture_output=True,
            timeout=30,
        )

        return True
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return False


def process_repo(
    repo: dict[str, Any],
    work_dir: str,
    run_analysis_step: bool = True,
    run_build: bool = True,
    run_tests: bool = True,
) -> RepoResult:
    """Process a single repository.

    Args:
        repo: Repository definition dict
        work_dir: Working directory for cloning
        run_analysis_step: Whether to run code analysis
        run_build: Whether to run build
        run_tests: Whether to run tests

    Returns:
        RepoResult with processing outcomes
    """
    import time

    start_time = time.time()

    # Extract repo info (support both formats)
    name = repo.get("name") or repo.get("repo_name", "").split("/")[-1]
    owner = repo.get("owner") or repo.get("repo_name", "/").split("/")[0]
    commit = repo.get("commit", "HEAD")
    url = repo.get("url") or f"https://github.com/{owner}/{name}"

    result = RepoResult(name=name, owner=owner, status="pending")

    # Clone
    repo_path = Path(work_dir) / name
    if not clone_repo(url, commit, str(repo_path)):
        result.status = "failed"
        result.error = "Failed to clone repository"
        result.duration_seconds = time.time() - start_time
        return result

    # Detect project type (Java with Maven or Gradle)
    project_info = detect_java_project(str(repo_path))
    if project_info["build_system"] == "unknown":
        result.status = "skipped"
        result.error = "Not a Java project: no Maven/Gradle build file detected"
        result.duration_seconds = time.time() - start_time
        return result

    # Build
    if run_build:
        runner = JavaRunner(str(repo_path))
        build_result = runner.compile()
        result.build_success = build_result.success

        if not build_result.success:
            result.status = "failed"
            result.error = f"Build failed: {build_result.stderr[:200]}"
            result.duration_seconds = time.time() - start_time
            return result

    # Run tests
    if run_tests:
        runner = JavaRunner(str(repo_path))
        test_result = runner.test()

        if test_result.test_results:
            result.tests_run = test_result.test_results.tests_run
            result.tests_passed = test_result.test_results.tests_run - test_result.test_results.failures - test_result.test_results.errors
            result.tests_failed = test_result.test_results.failures + test_result.test_results.errors

    # Run analysis
    if run_analysis_step:
        try:
            analysis = run_analysis(
                repo_path=str(repo_path),
                workspace_id=f"batch_{name}",
            )
            result.files_analyzed = analysis.get("files_analyzed", 0)
            result.entities_found = len(analysis.get("entities", []))
            result.smells_found = len(analysis.get("smells", []))
        except Exception as e:
            result.error = f"Analysis error: {str(e)[:100]}"
            # Don't fail entirely if just analysis fails
            pass

    result.status = "success"
    result.duration_seconds = time.time() - start_time

    return result


def run_batch(
    dataset_path: str,
    work_dir: str | None = None,
    limit: int | None = None,
    tags: list[str] | None = None,
    run_analysis: bool = True,
    run_build: bool = True,
    run_tests: bool = True,
) -> BatchResult:
    """Run batch processing on a dataset of repositories.

    Args:
        dataset_path: Path to YAML dataset file
        work_dir: Working directory for cloning (temp dir if None)
        limit: Maximum number of repos to process
        tags: Filter repos by tags (if supported)
        run_analysis: Whether to run code analysis
        run_build: Whether to run builds
        run_tests: Whether to run tests

    Returns:
        BatchResult with aggregated outcomes
    """
    # Load dataset
    repos = load_dataset(dataset_path)

    # Filter by tags if specified
    if tags:
        repos = [r for r in repos if any(t in r.get("tags", []) for t in tags)]

    # Apply limit
    if limit:
        repos = repos[:limit]

    # Set up work directory
    if work_dir is None:
        work_dir = tempfile.mkdtemp(prefix="untangle_batch_")

    work_path = Path(work_dir)
    work_path.mkdir(parents=True, exist_ok=True)

    # Initialize result
    result = BatchResult()
    result.started_at = datetime.now(timezone.utc).isoformat()

    # Process each repo
    for repo in repos:
        repo_result = process_repo(
            repo=repo,
            work_dir=str(work_path),
            run_analysis_step=run_analysis,
            run_build=run_build,
            run_tests=run_tests,
        )
        result.add_result(repo_result)

    result.completed_at = datetime.now(timezone.utc).isoformat()

    return result


def generate_batch_report(result: BatchResult, output_path: str | None = None) -> str:
    """Generate markdown report from batch results.

    Args:
        result: BatchResult to report on
        output_path: Optional file path to write report

    Returns:
        Report as markdown string
    """
    lines = [
        "# UNTANGLE Batch Processing Report",
        "",
        f"**Started**: {result.started_at}",
        f"**Completed**: {result.completed_at}",
        f"**Duration**: {result.total_duration_seconds:.1f}s",
        "",
        "## Summary",
        "",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Total Repos | {result.total_repos} |",
        f"| Successful | {result.successful} |",
        f"| Failed | {result.failed} |",
        f"| Skipped | {result.skipped} |",
        f"| Success Rate | {result.successful / result.total_repos * 100:.1f}% |" if result.total_repos > 0 else "",
        f"| Files Analyzed | {result.total_files_analyzed} |",
        f"| Entities Found | {result.total_entities} |",
        f"| Code Smells | {result.total_smells} |",
        "",
        "## Repository Results",
        "",
        "| Repository | Status | Duration | Files | Entities | Smells | Tests |",
        "|------------|--------|----------|-------|----------|--------|-------|",
    ]

    for repo in result.repo_results:
        status_icon = {"success": "✅", "failed": "❌", "skipped": "⏭️"}.get(repo.status, "?")
        tests_str = f"{repo.tests_passed}/{repo.tests_run}" if repo.tests_run > 0 else "-"
        lines.append(
            f"| {repo.owner}/{repo.name} | {status_icon} {repo.status} | {repo.duration_seconds:.1f}s | "
            f"{repo.files_analyzed} | {repo.entities_found} | {repo.smells_found} | {tests_str} |"
        )

    # Add errors section if any
    errors = [r for r in result.repo_results if r.error]
    if errors:
        lines.extend([
            "",
            "## Errors",
            "",
        ])
        for repo in errors:
            lines.append(f"- **{repo.owner}/{repo.name}**: {repo.error}")

    lines.append("")
    report = "\n".join(lines)

    if output_path:
        Path(output_path).write_text(report)

    return report
