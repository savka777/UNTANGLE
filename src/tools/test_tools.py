"""Test runner tool for UNTANGLE agents — detect and run Java test suites.

Supports:
- Java: Maven (mvn test), Gradle (gradle test)
"""

import subprocess
from pathlib import Path
from typing import Literal

from langchain_core.tools import tool

Language = Literal["java", "unknown"]


def _detect_language(workspace_path: str) -> Language:
    """Detect if workspace is a Java project."""
    base = Path(workspace_path)

    # Check for Java indicators
    if (base / "pom.xml").exists():
        return "java"
    if (base / "build.gradle").exists() or (base / "build.gradle.kts").exists():
        return "java"

    return "unknown"


# --- Java Test Support ---


def _is_docker_available() -> bool:
    """Check if Docker daemon is running."""
    import subprocess
    try:
        result = subprocess.run(
            ["docker", "version"], capture_output=True, timeout=5,
        )
        return result.returncode == 0
    except (subprocess.SubprocessError, FileNotFoundError):
        return False


def _check_java_prerequisites(workspace_path: str) -> tuple[bool, str]:
    """Check if Java build tools are available."""
    import shutil
    from pathlib import Path

    base = Path(workspace_path)

    # Check for wrappers first
    has_mvn_wrapper = (base / "mvnw").exists()
    has_gradle_wrapper = (base / "gradlew").exists()

    if has_mvn_wrapper or has_gradle_wrapper:
        return True, "wrapper"

    # Check for system tools
    has_mvn = shutil.which("mvn") is not None
    has_gradle = shutil.which("gradle") is not None

    if (base / "pom.xml").exists() and not has_mvn:
        return False, "Maven (mvn) not installed. Options: (1) Install Maven, (2) Add maven wrapper (mvnw), (3) Use sandbox mode"
    if (base / "build.gradle").exists() and not has_gradle:
        return False, "Gradle not installed. Options: (1) Install Gradle, (2) Add gradle wrapper (gradlew), (3) Use sandbox mode"

    return True, "system"


def _run_java_tests(workspace_path: str, test_path: str = "", java_version: str = "17", use_sandbox: bool = False) -> str:
    """Run Java tests (Maven or Gradle).

    Auto-detection: If Docker is available, prefers sandbox execution for consistent
    results regardless of host toolchain. Falls back to local when Docker unavailable.

    Error classification: Returns "INFRA_ERROR: ..." prefix for infrastructure problems
    (missing tools, Docker not running) vs normal "FAILED" for actual test failures.

    Args:
        workspace_path: Path to the Java project
        test_path: Specific test to run (optional)
        java_version: Target JDK version
        use_sandbox: If True, force sandbox; if False, auto-detect
    """
    from src.execution.java_runner import JavaRunner

    try:
        # Auto-detect: prefer Docker sandbox when available
        if not use_sandbox and _is_docker_available():
            use_sandbox = True

        if use_sandbox:
            if not _is_docker_available():
                return "INFRA_ERROR: Docker not available. Install Docker or use --no-sandbox."
            return _run_java_tests_sandboxed(workspace_path, test_path)

        # Local execution path — check prerequisites
        prereq_ok, prereq_msg = _check_java_prerequisites(workspace_path)
        if not prereq_ok:
            return f"INFRA_ERROR: {prereq_msg}"

        runner = JavaRunner(workspace_path, java_version)

        if runner.build_system == "unknown":
            return "INFRA_ERROR: Could not detect Java build system. Expected pom.xml (Maven) or build.gradle (Gradle)."

        result = runner.test(test_path=test_path)

        output = result.output
        if len(output) > 5000:
            output = output[:5000] + f"\n\n... truncated ({len(output)} total chars)"

        # Detect if build tool wasn't actually found
        if "not found" in output.lower() or "mvn: command not found" in output.lower():
            return f"INFRA_ERROR: Build tool not found. {output}\nConsider using sandbox mode or installing Maven/Gradle."

        status = "PASSED" if result.success else "FAILED"
        test_counts = {}
        if result.test_results:
            test_counts = {
                "tests_run": result.test_results.tests_run,
                "failures": result.test_results.failures,
                "errors": result.test_results.errors,
                "skipped": result.test_results.skipped,
                "passed": result.test_results.passed,
            }

        return "\n".join([
            f"Language:     Java",
            f"Build System: {runner.build_system}",
            f"Java Version: {java_version}",
            f"Status:       {status} (exit code {result.exit_code})",
            f"Counts:       {test_counts}",
            f"Build Time:   {result.build_time_seconds:.1f}s" if result.build_time_seconds else "",
            "",
            "Output:",
            output,
        ])

    except Exception as e:
        return f"INFRA_ERROR: Error running Java tests: {e}"


def _run_java_tests_sandboxed(workspace_path: str, test_path: str = "") -> str:
    """Run Java tests in Docker sandbox with auto-provisioned services."""
    try:
        from src.execution.sandbox import Sandbox, SandboxConfig

        config = SandboxConfig(readonly_source=False, network_mode="bridge", auto_services=True)
        sandbox = Sandbox(workspace_path, config=config)
        if not sandbox.is_available():
            return "INFRA_ERROR: Docker not available for sandbox execution"

        # Detect required services before running tests
        required_services = sandbox.detect_required_services()

        result = sandbox.test(test_path=test_path)

        output = result.stdout + result.stderr
        if len(output) > 5000:
            output = output[:5000] + f"\n\n... truncated"

        status = "PASSED" if result.success else "FAILED"

        # Build status lines
        lines = [
            f"Language:     Java",
            f"Environment:  Docker Sandbox",
        ]

        # Show auto-provisioned services
        if required_services:
            lines.append(f"Services:     {', '.join(required_services)} (auto-detected)")
        if result.services_started:
            lines.append(f"Started:      {', '.join(result.services_started)}")

        lines.extend([
            f"Status:       {status} (exit code {result.exit_code})",
            f"Duration:     {result.duration_seconds:.1f}s",
            "",
            "Output:",
            output,
        ])

        return "\n".join(lines)
    except Exception as e:
        return f"INFRA_ERROR: Error running sandboxed tests: {e}"


@tool
def run_tests(
    workspace_path: str,
    test_path: str = "",
    java_version: str = "17",
    use_sandbox: bool = False,
) -> str:
    """Run tests in a Java workspace.

    Supports Maven (mvn test) and Gradle (gradle test).

    Args:
        workspace_path: Path to the Java project workspace
        test_path: Specific test file/class to run (optional)
        java_version: JDK version (default: "17")
        use_sandbox: If True, run in Docker sandbox (recommended if mvn/gradle not installed)

    Returns:
        Test results summary with pass/fail counts and output
    """
    try:
        base = Path(workspace_path).resolve()
        if not base.exists():
            return f"Error: Workspace not found: {workspace_path}"

        # Detect language
        lang = _detect_language(workspace_path)

        if lang == "java":
            return _run_java_tests(workspace_path, test_path, java_version, use_sandbox)
        else:
            return (
                "Error: Not a Java project.\n"
                "Expected pom.xml (Maven) or build.gradle (Gradle)"
            )

    except Exception as e:
        return f"Error running tests: {e}"


@tool
def compile_java(workspace_path: str, clean: bool = False, java_version: str = "17", use_sandbox: bool = False) -> str:
    """Compile a Java project without running tests.

    Args:
        workspace_path: Path to the Java project
        clean: If True, run clean before compile
        java_version: Target JDK version (default: "17")
        use_sandbox: If True, compile in Docker sandbox

    Returns:
        Compilation result with status and output
    """
    from src.execution.java_runner import JavaRunner

    try:
        base = Path(workspace_path).resolve()
        if not base.exists():
            return f"INFRA_ERROR: Workspace not found: {workspace_path}"

        # Auto-detect: prefer Docker sandbox when available
        if not use_sandbox and _is_docker_available():
            use_sandbox = True

        # Check prerequisites for local execution
        if not use_sandbox:
            prereq_ok, prereq_msg = _check_java_prerequisites(workspace_path)
            if not prereq_ok:
                return f"INFRA_ERROR: {prereq_msg}"

        if use_sandbox:
            if not _is_docker_available():
                return "INFRA_ERROR: Docker not available. Install Docker or use --no-sandbox."
            try:
                from src.execution.sandbox import Sandbox, SandboxConfig
                config = SandboxConfig(readonly_source=False, network_mode="bridge")
                sandbox = Sandbox(workspace_path, config=config)
                result = sandbox.compile()
                status = "SUCCESS" if result.success else "FAILED"
                return "\n".join([
                    f"Build System: sandbox",
                    f"Environment:  Docker",
                    f"Status:       {status} (exit code {result.exit_code})",
                    f"Duration:     {result.duration_seconds:.1f}s",
                    "",
                    "Output:",
                    result.stdout + result.stderr,
                ])
            except Exception as e:
                return f"INFRA_ERROR: Error with sandbox compilation: {e}"

        runner = JavaRunner(workspace_path, java_version)

        if runner.build_system == "unknown":
            return "INFRA_ERROR: Not a Java project. Expected pom.xml or build.gradle"

        result = runner.compile(clean=clean)

        output = result.output
        if len(output) > 3000:
            output = output[:3000] + f"\n\n... truncated"

        # Detect if build tool wasn't actually found
        if "not found" in output.lower():
            return f"INFRA_ERROR: Build tool not found. {output}\nConsider using use_sandbox=True."

        status = "SUCCESS" if result.success else "FAILED"
        return "\n".join([
            f"Build System: {runner.build_system}",
            f"Java Version: {java_version}",
            f"Clean:        {clean}",
            f"Status:       {status} (exit code {result.exit_code})",
            f"Build Time:   {result.build_time_seconds:.1f}s" if result.build_time_seconds else "",
            "",
            "Output:",
            output,
        ])

    except Exception as e:
        return f"INFRA_ERROR: Error compiling: {e}"


@tool
def detect_project(workspace_path: str) -> str:
    """Detect Java project type, build system, and test framework.

    Args:
        workspace_path: Path to the project

    Returns:
        Project information including build system and test framework
    """
    base = Path(workspace_path).resolve()
    if not base.exists():
        return f"Error: Workspace not found: {workspace_path}"

    lang = _detect_language(workspace_path)

    if lang == "java":
        from src.execution.java_runner import detect_java_project

        info = detect_java_project(workspace_path)
        return "\n".join([
            f"Language:       Java",
            f"Build System:   {info['build_system']}",
            f"Java Version:   {info['java_version'] or 'unknown'}",
            f"Test Framework: {info['test_framework']}",
            f"Has Wrapper:    {info['has_wrapper']}",
        ])

    else:
        return "Could not detect project type. Expected Java project with pom.xml or build.gradle."
