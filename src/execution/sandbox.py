"""Sandbox execution environment for UNTANGLE.

Provides isolated Docker-based environments for running Java builds and tests,
with automatic detection and provisioning of required infrastructure services
(MongoDB, Redis, PostgreSQL, etc.).
"""

import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# Service definitions: dependency artifact patterns -> Docker config
SERVICE_DEFINITIONS = {
    "mongodb": {
        "artifacts": ["mongo-java-driver", "mongodb-driver", "mongobee", "spring-data-mongodb"],
        "image": "mongo:6",
        "port": 27017,
        "env": {},
        "health_check": ["mongosh", "--eval", "db.adminCommand('ping')"],
        "health_timeout": 30,
    },
    "redis": {
        "artifacts": ["jedis", "lettuce", "spring-data-redis", "redisson"],
        "image": "redis:7-alpine",
        "port": 6379,
        "env": {},
        "health_check": ["redis-cli", "ping"],
        "health_timeout": 10,
    },
    "postgresql": {
        "artifacts": ["postgresql", "spring-data-jpa", "hibernate-core"],
        "image": "postgres:15-alpine",
        "port": 5432,
        "env": {"POSTGRES_PASSWORD": "test", "POSTGRES_DB": "testdb"},
        "health_check": ["pg_isready", "-U", "postgres"],
        "health_timeout": 30,
    },
    "mysql": {
        "artifacts": ["mysql-connector-java", "mysql-connector-j"],
        "image": "mysql:8",
        "port": 3306,
        "env": {"MYSQL_ROOT_PASSWORD": "test", "MYSQL_DATABASE": "testdb"},
        "health_check": ["mysqladmin", "ping", "-h", "localhost"],
        "health_timeout": 60,
    },
    "elasticsearch": {
        "artifacts": ["elasticsearch", "spring-data-elasticsearch"],
        "image": "elasticsearch:8.11.0",
        "port": 9200,
        "env": {"discovery.type": "single-node", "xpack.security.enabled": "false"},
        "health_check": ["curl", "-s", "http://localhost:9200/_cluster/health"],
        "health_timeout": 60,
    },
    "rabbitmq": {
        "artifacts": ["amqp-client", "spring-rabbit", "spring-amqp"],
        "image": "rabbitmq:3-alpine",
        "port": 5672,
        "env": {},
        "health_check": ["rabbitmq-diagnostics", "check_running"],
        "health_timeout": 30,
    },
    "kafka": {
        "artifacts": ["kafka-clients", "spring-kafka"],
        "image": "confluentinc/cp-kafka:7.5.0",
        "port": 9092,
        "env": {
            "KAFKA_NODE_ID": "1",
            "KAFKA_LISTENER_SECURITY_PROTOCOL_MAP": "CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT",
            "KAFKA_LISTENERS": "PLAINTEXT://:9092,CONTROLLER://:9093",
            "KAFKA_PROCESS_ROLES": "broker,controller",
            "KAFKA_CONTROLLER_QUORUM_VOTERS": "1@localhost:9093",
            "KAFKA_CONTROLLER_LISTENER_NAMES": "CONTROLLER",
            "CLUSTER_ID": "MkU3OEVBNTcwNTJENDM2Qk",
        },
        "health_check": ["kafka-broker-api-versions", "--bootstrap-server", "localhost:9092"],
        "health_timeout": 60,
    },
}


# Java version to Docker image mapping (all images support linux/arm64 for Apple Silicon)
JAVA_VERSION_IMAGES = {
    "1.7": "maven:3.8-amazoncorretto-8",    # Java 7 projects work on Java 8
    "1.8": "maven:3.8-amazoncorretto-8",    # Amazon Corretto has ARM64 support
    "8": "maven:3.8-amazoncorretto-8",
    "9": "maven:3.9-eclipse-temurin-11",
    "10": "maven:3.9-eclipse-temurin-11",
    "11": "maven:3.9-eclipse-temurin-11",
    "17": "maven:3.9-eclipse-temurin-17",
    "21": "maven:3.9-eclipse-temurin-21",
}


@dataclass
class SandboxConfig:
    """Configuration for sandbox environment."""

    # Docker image with Java/Maven/Gradle pre-installed
    image: str = "maven:3.9-eclipse-temurin-17"

    # Resource limits
    memory_limit: str = "2g"
    cpu_limit: str = "2"

    # Timeout in seconds
    timeout: int = 600

    # Mount options
    readonly_source: bool = False  # RW needed for Maven/Gradle build output

    # Network
    network_mode: str = "bridge"  # Will be overridden if services are started

    # Auto-detect and start required services
    auto_services: bool = True

    # Auto-detect Java version from pom.xml
    auto_java_version: bool = True


@dataclass
class SandboxResult:
    """Result of sandbox execution."""

    success: bool
    exit_code: int
    stdout: str
    stderr: str
    duration_seconds: float
    container_id: str | None = None
    services_started: list[str] = field(default_factory=list)


class Sandbox:
    """Docker-based sandbox for isolated Java execution with auto-provisioned services.

    Provides:
    - Consistent Java/Maven/Gradle environment
    - Automatic detection of required services (MongoDB, Redis, etc.)
    - Auto-provisioning of service containers
    - Isolated Docker network for service communication
    - Resource limits to prevent runaway builds
    """

    def __init__(
        self,
        workspace_path: str | Path,
        config: SandboxConfig | None = None,
    ) -> None:
        self.workspace_path = Path(workspace_path).resolve()
        self.config = config or SandboxConfig()
        self._container_id: str | None = None
        self._network_id: str | None = None
        self._service_containers: dict[str, str] = {}  # service_name -> container_id
        self._session_id = uuid.uuid4().hex[:8]
        self._detected_java_version: str | None = None

        # Auto-detect Gradle projects and switch image
        if self.config.image == "maven:3.9-eclipse-temurin-17":
            if (self.workspace_path / "build.gradle").exists() or (
                self.workspace_path / "build.gradle.kts"
            ).exists():
                self.config.image = "gradle:8-jdk17"
            # Auto-detect Java version from pom.xml
            elif self.config.auto_java_version:
                detected_version = self._detect_java_version()
                if detected_version and detected_version in JAVA_VERSION_IMAGES:
                    self.config.image = JAVA_VERSION_IMAGES[detected_version]
                    self._detected_java_version = detected_version

    def _detect_java_version(self) -> str | None:
        """Detect target Java version from pom.xml or build.gradle.

        Returns the Java version string (e.g., "1.8", "11", "17") or None.
        """
        pom_path = self.workspace_path / "pom.xml"
        if pom_path.exists():
            try:
                tree = ET.parse(pom_path)
                root = tree.getroot()

                # Look for maven.compiler.source/target in properties
                for elem in root.iter():
                    tag = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
                    if tag in ("maven.compiler.source", "maven.compiler.target", "java.version"):
                        if elem.text:
                            return elem.text.strip()
                    # Look for <source> or <target> in compiler plugin config
                    if tag in ("source", "target") and elem.text:
                        version = elem.text.strip()
                        # Validate it looks like a Java version
                        if version.replace(".", "").isdigit():
                            return version
            except ET.ParseError:
                pass

        # TODO: Add Gradle detection
        return None

    def is_available(self) -> bool:
        """Check if Docker is available."""
        try:
            result = subprocess.run(
                ["docker", "version"],
                capture_output=True,
                timeout=5,
            )
            return result.returncode == 0
        except (subprocess.SubprocessError, FileNotFoundError):
            return False

    def detect_required_services(self) -> list[str]:
        """Detect which services are needed based on project dependencies.

        Scans pom.xml or build.gradle for dependency artifacts that indicate
        the need for specific infrastructure services.

        Returns:
            List of service names (e.g., ["mongodb", "redis"])
        """
        required = []

        # Scan pom.xml
        pom_path = self.workspace_path / "pom.xml"
        if pom_path.exists():
            try:
                tree = ET.parse(pom_path)
                root = tree.getroot()
                # Handle Maven namespace
                ns = {"m": "http://maven.apache.org/POM/4.0.0"}

                # Find all artifactId elements
                artifacts = []
                for elem in root.iter():
                    if elem.tag.endswith("artifactId") and elem.text:
                        artifacts.append(elem.text.lower())

                # Match against service definitions
                for service_name, service_def in SERVICE_DEFINITIONS.items():
                    for artifact_pattern in service_def["artifacts"]:
                        if any(artifact_pattern.lower() in a for a in artifacts):
                            if service_name not in required:
                                required.append(service_name)
                            break
            except ET.ParseError:
                pass

        # Scan build.gradle
        gradle_path = self.workspace_path / "build.gradle"
        if gradle_path.exists():
            try:
                content = gradle_path.read_text().lower()
                for service_name, service_def in SERVICE_DEFINITIONS.items():
                    for artifact_pattern in service_def["artifacts"]:
                        if artifact_pattern.lower() in content:
                            if service_name not in required:
                                required.append(service_name)
                            break
            except Exception:
                pass

        return required

    def _create_network(self) -> str:
        """Create a Docker network for this sandbox session."""
        network_name = f"untangle-{self._session_id}"
        result = subprocess.run(
            ["docker", "network", "create", network_name],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            # Network might already exist
            if "already exists" not in result.stderr:
                raise RuntimeError(f"Failed to create network: {result.stderr}")
        return network_name

    def _remove_network(self) -> None:
        """Remove the sandbox Docker network."""
        if self._network_id:
            subprocess.run(
                ["docker", "network", "rm", self._network_id],
                capture_output=True,
            )
            self._network_id = None

    def _start_service(self, service_name: str) -> str | None:
        """Start a service container.

        Returns the container ID if successful, None otherwise.
        """
        if service_name not in SERVICE_DEFINITIONS:
            return None

        service_def = SERVICE_DEFINITIONS[service_name]
        container_name = f"untangle-{service_name}-{self._session_id}"

        # Build docker run command
        cmd = [
            "docker", "run",
            "-d",  # Detached
            "--rm",  # Remove when stopped
            f"--name={container_name}",
            f"--network={self._network_id}",
            f"--network-alias={service_name}",  # Allows connecting via service name
        ]

        # Add environment variables
        for key, value in service_def.get("env", {}).items():
            cmd.extend(["-e", f"{key}={value}"])

        cmd.append(service_def["image"])

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            return None

        container_id = result.stdout.strip()

        # Wait for service to be healthy
        health_check = service_def.get("health_check")
        health_timeout = service_def.get("health_timeout", 30)

        if health_check:
            start_time = time.time()
            while time.time() - start_time < health_timeout:
                check_result = subprocess.run(
                    ["docker", "exec", container_id] + health_check,
                    capture_output=True,
                    timeout=10,
                )
                if check_result.returncode == 0:
                    return container_id
                time.sleep(1)

            # Health check failed, stop container
            subprocess.run(["docker", "stop", container_id], capture_output=True, timeout=10)
            return None

        return container_id

    def _stop_services(self) -> None:
        """Stop all service containers."""
        for service_name, container_id in self._service_containers.items():
            try:
                subprocess.run(
                    ["docker", "stop", container_id],
                    capture_output=True,
                    timeout=30,
                )
            except Exception:
                pass
        self._service_containers.clear()

    def start_services(self, services: list[str] | None = None) -> list[str]:
        """Start required service containers.

        Args:
            services: List of service names to start. If None, auto-detects.

        Returns:
            List of successfully started service names.
        """
        if services is None:
            services = self.detect_required_services()

        if not services:
            return []

        # Create network if needed
        if not self._network_id:
            self._network_id = self._create_network()

        started = []
        for service_name in services:
            container_id = self._start_service(service_name)
            if container_id:
                self._service_containers[service_name] = container_id
                started.append(service_name)

        return started

    def cleanup(self) -> None:
        """Clean up all containers and network."""
        self._stop_services()
        self._remove_network()

    def run(
        self,
        command: list[str],
        workdir: str = "/workspace",
        env: dict[str, str] | None = None,
    ) -> SandboxResult:
        """Run a command in the sandbox.

        Args:
            command: Command to run (e.g., ["mvn", "test"])
            workdir: Working directory inside container
            env: Environment variables to set

        Returns:
            SandboxResult with output and status
        """
        start_time = time.time()

        # Build docker run command
        docker_cmd = [
            "docker", "run",
            "--rm",  # Remove container after run
            f"--memory={self.config.memory_limit}",
            f"--cpus={self.config.cpu_limit}",
            "-v", f"{self.workspace_path}:/workspace:{'ro' if self.config.readonly_source else 'rw'}",
            "-w", workdir,
        ]

        # Use custom network if services are running
        if self._network_id:
            docker_cmd.extend([f"--network={self._network_id}"])
        else:
            docker_cmd.extend([f"--network={self.config.network_mode}"])

        # Add persistent dependency cache volumes
        if "maven" in self.config.image or (self.workspace_path / "pom.xml").exists():
            docker_cmd.extend(["-v", "untangle-m2-cache:/root/.m2"])
        if "gradle" in self.config.image or (self.workspace_path / "build.gradle").exists():
            docker_cmd.extend(["-v", "untangle-gradle-cache:/root/.gradle"])

        # Add environment variables
        if env:
            for key, value in env.items():
                docker_cmd.extend(["-e", f"{key}={value}"])

        # Add image and command
        docker_cmd.append(self.config.image)
        docker_cmd.extend(command)

        try:
            result = subprocess.run(
                docker_cmd,
                capture_output=True,
                timeout=self.config.timeout,
                text=True,
            )

            duration = time.time() - start_time

            return SandboxResult(
                success=result.returncode == 0,
                exit_code=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
                duration_seconds=duration,
                services_started=list(self._service_containers.keys()),
            )

        except subprocess.TimeoutExpired as e:
            duration = time.time() - start_time
            return SandboxResult(
                success=False,
                exit_code=-1,
                stdout=e.stdout.decode() if e.stdout else "",
                stderr=f"Timeout after {self.config.timeout}s",
                duration_seconds=duration,
                services_started=list(self._service_containers.keys()),
            )

        except Exception as e:
            duration = time.time() - start_time
            return SandboxResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=str(e),
                duration_seconds=duration,
                services_started=list(self._service_containers.keys()),
            )

    def compile(self) -> SandboxResult:
        """Compile the project in sandbox."""
        if (self.workspace_path / "pom.xml").exists():
            return self.run(["mvn", "compile", "-q", "-B"])
        elif (self.workspace_path / "build.gradle").exists():
            return self.run(["gradle", "compileJava", "-q"])
        else:
            return SandboxResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr="Unknown build system",
                duration_seconds=0,
            )

    def test(self, test_path: str = "", auto_services: bool | None = None) -> SandboxResult:
        """Run tests in sandbox with auto-provisioned services.

        Args:
            test_path: Specific test class or method to run (optional).
            auto_services: Override config.auto_services for this run.

        Returns:
            SandboxResult with test output and status.
        """
        should_auto_services = auto_services if auto_services is not None else self.config.auto_services

        # Auto-start required services
        services_started = []
        if should_auto_services:
            services_started = self.start_services()

        try:
            if (self.workspace_path / "pom.xml").exists():
                cmd = ["mvn", "test", "-B"]
                if test_path:
                    cmd.extend(["-Dtest=" + test_path, "-pl", "."])
                result = self.run(cmd)
            elif (self.workspace_path / "build.gradle").exists():
                cmd = ["gradle", "test"]
                if test_path:
                    cmd.extend(["--tests", test_path])
                result = self.run(cmd)
            else:
                result = SandboxResult(
                    success=False,
                    exit_code=-1,
                    stdout="",
                    stderr="Unknown build system",
                    duration_seconds=0,
                )

            result.services_started = services_started
            return result

        finally:
            # Clean up services after tests
            if should_auto_services:
                self.cleanup()

    def verify(self) -> SandboxResult:
        """Run full verification (compile + test) in sandbox."""
        # Auto-start required services
        services_started = []
        if self.config.auto_services:
            services_started = self.start_services()

        try:
            if (self.workspace_path / "pom.xml").exists():
                result = self.run(["mvn", "verify", "-B"])
            elif (self.workspace_path / "build.gradle").exists():
                result = self.run(["gradle", "check"])
            else:
                result = SandboxResult(
                    success=False,
                    exit_code=-1,
                    stdout="",
                    stderr="Unknown build system",
                    duration_seconds=0,
                )

            result.services_started = services_started
            return result

        finally:
            if self.config.auto_services:
                self.cleanup()


def check_sandbox_available(image: str = "maven:3.9-eclipse-temurin-17") -> tuple[bool, str]:
    """Check if sandbox environment is available.

    Args:
        image: Docker image to check for (default: Maven image)

    Returns:
        Tuple of (is_available, reason)
    """
    sandbox = Sandbox("/tmp")
    if not sandbox.is_available():
        return False, "Docker not installed or not running"

    # Check if we can pull the image
    try:
        result = subprocess.run(
            ["docker", "image", "inspect", image],
            capture_output=True,
            timeout=5,
        )
        if result.returncode != 0:
            # Try to pull
            pull_result = subprocess.run(
                ["docker", "pull", image],
                capture_output=True,
                timeout=300,
            )
            if pull_result.returncode != 0:
                return False, f"Could not pull Docker image: {image}"
    except Exception as e:
        return False, f"Docker check failed: {e}"

    return True, "Sandbox ready"
