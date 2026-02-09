"""Java build and test runner for UNTANGLE — Maven/Gradle support with JDK management.

Adapted from FreshBrew (https://github.com/mrcabbage972/freshbrew) with modifications
for UNTANGLE's refactoring workflow.
"""

import os
import re
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

BuildSystem = Literal["maven", "gradle", "unknown"]


@dataclass
class TestResults:
    """Parsed test results from Maven/Gradle output."""

    tests_run: int = 0
    failures: int = 0
    errors: int = 0
    skipped: int = 0

    @property
    def passed(self) -> int:
        return self.tests_run - self.failures - self.errors - self.skipped

    @property
    def success(self) -> bool:
        return self.failures == 0 and self.errors == 0


@dataclass
class BuildResult:
    """Result of a build/test operation."""

    success: bool
    exit_code: int
    stdout: str
    stderr: str
    test_results: TestResults | None = None
    build_time_seconds: float | None = None

    @property
    def output(self) -> str:
        return self.stdout + "\n" + self.stderr


class JavaRunner:
    """Manages Java builds and tests via Maven or Gradle."""

    # Common JDK paths on different systems
    JDK_PATHS = {
        "darwin": [
            "/Library/Java/JavaVirtualMachines",
            "/usr/local/opt/openjdk",
            "/opt/homebrew/opt/openjdk",
        ],
        "linux": [
            "/usr/lib/jvm",
            "/usr/java",
            "/opt/java",
        ],
    }

    def __init__(self, workspace_path: str, java_version: str = "17"):
        """Initialize Java runner.

        Args:
            workspace_path: Path to the Java project workspace
            java_version: Target JDK version (8, 11, 17, 21)
        """
        self.workspace_path = Path(workspace_path).resolve()
        self.java_version = java_version
        self._build_system: BuildSystem | None = None

    @property
    def build_system(self) -> BuildSystem:
        """Detect the build system (Maven or Gradle)."""
        if self._build_system is None:
            self._build_system = self._detect_build_system()
        return self._build_system

    def _detect_build_system(self) -> BuildSystem:
        """Auto-detect Maven vs Gradle."""
        # Check for Maven
        if (self.workspace_path / "pom.xml").exists():
            return "maven"

        # Check for Gradle
        if (self.workspace_path / "build.gradle").exists():
            return "gradle"
        if (self.workspace_path / "build.gradle.kts").exists():
            return "gradle"

        return "unknown"

    def _has_maven_wrapper(self) -> bool:
        """Check if Maven wrapper is available."""
        mvnw = self.workspace_path / "mvnw"
        wrapper_props = self.workspace_path / ".mvn" / "wrapper" / "maven-wrapper.properties"
        return mvnw.exists() and wrapper_props.exists()

    def _has_gradle_wrapper(self) -> bool:
        """Check if Gradle wrapper is available."""
        gradlew = self.workspace_path / "gradlew"
        return gradlew.exists()

    def _ensure_executable(self, path: Path) -> None:
        """Ensure a file is executable."""
        if path.exists():
            current = os.stat(path).st_mode
            os.chmod(path, current | 0o111)

    def _get_maven_cmd(self) -> str:
        """Get the Maven command (wrapper or system)."""
        if self._has_maven_wrapper():
            mvnw = self.workspace_path / "mvnw"
            self._ensure_executable(mvnw)
            return "./mvnw"
        return "mvn"

    def _get_gradle_cmd(self) -> str:
        """Get the Gradle command (wrapper or system)."""
        if self._has_gradle_wrapper():
            gradlew = self.workspace_path / "gradlew"
            self._ensure_executable(gradlew)
            return "./gradlew"
        return "gradle"

    def _run_command(
        self,
        cmd: list[str],
        timeout: int = 600,
    ) -> BuildResult:
        """Run a command and capture output."""
        import time

        start = time.time()
        try:
            result = subprocess.run(
                cmd,
                cwd=str(self.workspace_path),
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            elapsed = time.time() - start

            return BuildResult(
                success=result.returncode == 0,
                exit_code=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
                build_time_seconds=elapsed,
            )
        except subprocess.TimeoutExpired:
            return BuildResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=f"Command timed out after {timeout} seconds",
                build_time_seconds=timeout,
            )
        except Exception as e:
            return BuildResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=f"Command failed: {e}",
            )

    def compile(self, clean: bool = False) -> BuildResult:
        """Compile the project without running tests.

        Args:
            clean: If True, run clean before compile

        Returns:
            BuildResult with compilation status
        """
        if self.build_system == "maven":
            return self._maven_compile(clean)
        elif self.build_system == "gradle":
            return self._gradle_compile(clean)
        else:
            return BuildResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr="Unknown build system. Expected pom.xml (Maven) or build.gradle (Gradle).",
            )

    def _maven_compile(self, clean: bool = False) -> BuildResult:
        """Run Maven compile."""
        cmd = [
            self._get_maven_cmd(),
            "compile",
            "--batch-mode",
            "-Dorg.slf4j.simpleLogger.log.org.apache.maven.cli.transfer.Slf4jMavenTransferListener=warn",
            f"-Dmaven.compiler.source={self.java_version}",
            f"-Dmaven.compiler.target={self.java_version}",
        ]
        if clean:
            cmd.insert(1, "clean")

        return self._run_command(cmd)

    def _gradle_compile(self, clean: bool = False) -> BuildResult:
        """Run Gradle compile."""
        cmd = [self._get_gradle_cmd()]
        if clean:
            cmd.append("clean")
        cmd.extend([
            "compileJava",
            "--no-daemon",
            "-q",
        ])
        return self._run_command(cmd)

    def test(
        self,
        test_path: str = "",
        clean: bool = False,
        skip_tests: bool = False,
    ) -> BuildResult:
        """Run tests.

        Args:
            test_path: Specific test class or method to run (optional)
            clean: If True, run clean before test
            skip_tests: If True, compile only without running tests

        Returns:
            BuildResult with test status and parsed results
        """
        if self.build_system == "maven":
            result = self._maven_test(test_path, clean, skip_tests)
        elif self.build_system == "gradle":
            result = self._gradle_test(test_path, clean, skip_tests)
        else:
            return BuildResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr="Unknown build system.",
            )

        # Parse test results from output
        if not skip_tests:
            result.test_results = self._parse_test_output(result.output)

        return result

    def _maven_test(
        self,
        test_path: str = "",
        clean: bool = False,
        skip_tests: bool = False,
    ) -> BuildResult:
        """Run Maven test."""
        cmd = [
            self._get_maven_cmd(),
            "verify" if not skip_tests else "compile",
            "--batch-mode",
            "-Dorg.slf4j.simpleLogger.log.org.apache.maven.cli.transfer.Slf4jMavenTransferListener=warn",
            f"-Dmaven.compiler.source={self.java_version}",
            f"-Dmaven.compiler.target={self.java_version}",
        ]

        if clean:
            cmd.insert(1, "clean")

        if skip_tests:
            cmd.extend(["-DskipTests", "-DskipITs"])
        elif test_path:
            # Run specific test class
            cmd.append(f"-Dtest={test_path}")

        return self._run_command(cmd)

    def _gradle_test(
        self,
        test_path: str = "",
        clean: bool = False,
        skip_tests: bool = False,
    ) -> BuildResult:
        """Run Gradle test."""
        cmd = [self._get_gradle_cmd()]

        if clean:
            cmd.append("clean")

        if skip_tests:
            cmd.extend(["build", "-x", "test"])
        else:
            cmd.append("test")
            if test_path:
                cmd.append(f"--tests={test_path}")

        cmd.extend(["--no-daemon", "-q"])
        return self._run_command(cmd)

    def _parse_test_output(self, output: str) -> TestResults:
        """Parse test results from Maven/Gradle output."""
        results = TestResults()

        # Maven format: "Tests run: X, Failures: Y, Errors: Z, Skipped: W"
        maven_pattern = r"Tests run:\s*(\d+),\s*Failures:\s*(\d+),\s*Errors:\s*(\d+),\s*Skipped:\s*(\d+)"
        matches = re.findall(maven_pattern, output)

        if matches:
            for match in matches:
                results.tests_run += int(match[0])
                results.failures += int(match[1])
                results.errors += int(match[2])
                results.skipped += int(match[3])
            return results

        # Gradle format: "X tests completed, Y failed"
        gradle_pattern = r"(\d+)\s+tests?\s+completed,\s+(\d+)\s+failed"
        gradle_match = re.search(gradle_pattern, output)
        if gradle_match:
            results.tests_run = int(gradle_match.group(1))
            results.failures = int(gradle_match.group(2))
            return results

        return results

    def install(self, skip_tests: bool = True) -> BuildResult:
        """Install the project (Maven install or Gradle publishToMavenLocal).

        Args:
            skip_tests: If True, skip tests during install

        Returns:
            BuildResult with install status
        """
        if self.build_system == "maven":
            cmd = [
                self._get_maven_cmd(),
                "install",
                "--batch-mode",
                "-Dorg.slf4j.simpleLogger.log.org.apache.maven.cli.transfer.Slf4jMavenTransferListener=warn",
                f"-Dmaven.compiler.source={self.java_version}",
                f"-Dmaven.compiler.target={self.java_version}",
            ]
            if skip_tests:
                cmd.extend(["-DskipTests", "-DskipITs"])
            return self._run_command(cmd)

        elif self.build_system == "gradle":
            cmd = [self._get_gradle_cmd(), "publishToMavenLocal", "--no-daemon"]
            if skip_tests:
                cmd.extend(["-x", "test"])
            return self._run_command(cmd)

        return BuildResult(
            success=False,
            exit_code=-1,
            stdout="",
            stderr="Unknown build system.",
        )

    def get_java_version_from_pom(self) -> str | None:
        """Extract Java version from pom.xml if available."""
        pom_path = self.workspace_path / "pom.xml"
        if not pom_path.exists():
            return None

        try:
            tree = ET.parse(pom_path)
            root = tree.getroot()

            # Handle Maven namespace
            ns = {"m": "http://maven.apache.org/POM/4.0.0"}

            # Check common locations for Java version
            for xpath in [
                ".//m:properties/m:java.version",
                ".//m:properties/m:maven.compiler.source",
                ".//m:properties/m:maven.compiler.target",
                ".//properties/java.version",
                ".//properties/maven.compiler.source",
            ]:
                elem = root.find(xpath, ns)
                if elem is not None and elem.text:
                    # Normalize version (1.8 -> 8, 11 -> 11, etc.)
                    version = elem.text.strip()
                    if version.startswith("1."):
                        version = version[2:]
                    return version

        except Exception:
            pass

        return None

    def detect_test_framework(self) -> str:
        """Detect the test framework (JUnit 4, JUnit 5, TestNG)."""
        pom_path = self.workspace_path / "pom.xml"
        gradle_path = self.workspace_path / "build.gradle"

        # Check pom.xml
        if pom_path.exists():
            try:
                content = pom_path.read_text()
                if "junit-jupiter" in content or "junit-bom" in content:
                    return "junit5"
                if "junit" in content:
                    return "junit4"
                if "testng" in content:
                    return "testng"
            except Exception:
                pass

        # Check build.gradle
        if gradle_path.exists():
            try:
                content = gradle_path.read_text()
                if "junit-jupiter" in content or "useJUnitPlatform" in content:
                    return "junit5"
                if "junit" in content:
                    return "junit4"
                if "testng" in content:
                    return "testng"
            except Exception:
                pass

        return "unknown"


def detect_java_project(workspace_path: str) -> dict:
    """Detect Java project characteristics.

    Returns a dict with:
        - build_system: "maven" | "gradle" | "unknown"
        - java_version: detected version or None
        - test_framework: "junit4" | "junit5" | "testng" | "unknown"
        - has_wrapper: bool
    """
    runner = JavaRunner(workspace_path)

    return {
        "build_system": runner.build_system,
        "java_version": runner.get_java_version_from_pom(),
        "test_framework": runner.detect_test_framework(),
        "has_wrapper": runner._has_maven_wrapper() or runner._has_gradle_wrapper(),
    }
