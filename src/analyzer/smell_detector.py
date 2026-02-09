"""Code smell detection for Java codebases."""

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from src.analyzer.java_parser import JavaClass, JavaFile, JavaMethod, JavaParser


class SmellSeverity(Enum):
    """Severity levels for code smells."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class SmellType(Enum):
    """Types of code smells detected."""

    GOD_CLASS = "god_class"
    LONG_METHOD = "long_method"
    LONG_FILE = "long_file"
    DEEP_NESTING = "deep_nesting"
    HIGH_COUPLING = "high_coupling"
    MISSING_TESTS = "missing_tests"
    TOO_MANY_PARAMS = "too_many_params"
    FEATURE_ENVY = "feature_envy"
    DATA_CLUMP = "data_clump"


@dataclass
class CodeSmell:
    """Represents a detected code smell."""

    smell_type: SmellType
    severity: SmellSeverity
    message: str
    file_path: str
    line_start: int
    line_end: int
    entity_name: str  # Class/method name
    suggestion: str = ""
    metrics: dict = field(default_factory=dict)  # Supporting data

    def to_dict(self) -> dict:
        """Serialize to dictionary."""
        return {
            "type": self.smell_type.value,
            "severity": self.severity.value,
            "message": self.message,
            "file": self.file_path,
            "line_start": self.line_start,
            "line_end": self.line_end,
            "entity": self.entity_name,
            "suggestion": self.suggestion,
            "metrics": self.metrics,
        }


@dataclass
class SmellReport:
    """Full code smell analysis report."""

    total_files: int = 0
    total_smells: int = 0
    smells_by_severity: dict[str, int] = field(default_factory=dict)
    smells_by_type: dict[str, int] = field(default_factory=dict)
    smells: list[CodeSmell] = field(default_factory=list)
    files_with_smells: set[str] = field(default_factory=set)

    def add_smell(self, smell: CodeSmell) -> None:
        """Add a smell to the report."""
        self.smells.append(smell)
        self.total_smells += 1
        self.files_with_smells.add(smell.file_path)

        # Update counters
        sev = smell.severity.value
        self.smells_by_severity[sev] = self.smells_by_severity.get(sev, 0) + 1

        stype = smell.smell_type.value
        self.smells_by_type[stype] = self.smells_by_type.get(stype, 0) + 1


@dataclass
class SmellThresholds:
    """Configurable thresholds for smell detection."""

    # God class
    god_class_method_count: int = 15
    god_class_line_count: int = 300

    # Long method
    long_method_lines: int = 25

    # Long file
    long_file_lines: int = 500

    # Parameters
    too_many_params: int = 5

    # Coupling
    high_coupling_threshold: int = 8  # interfaces/dependencies


class SmellDetector:
    """Detects code smells in Java codebases."""

    def __init__(self, thresholds: SmellThresholds | None = None) -> None:
        self.java_parser = JavaParser()
        self.thresholds = thresholds or SmellThresholds()
        self._test_files: set[str] = set()

    def analyze_directory(self, directory: str | Path) -> SmellReport:
        """Analyze all Java files in a directory for code smells."""
        dir_path = Path(directory)
        report = SmellReport()

        # First pass: identify test files
        self._identify_test_files(dir_path)

        # Analyze Java files
        for file_path in self.java_parser.iter_java_files(dir_path):
            try:
                java_file = self.java_parser.parse_file(file_path)
                rel_path = str(file_path.relative_to(dir_path))
                report.total_files += 1
                self._analyze_java_file(java_file, rel_path, report)
            except Exception as e:
                print(f"Warning: Failed to analyze {file_path}: {e}")

        return report

    def analyze_file(self, file_path: str | Path) -> SmellReport:
        """Analyze a single Java file for code smells."""
        report = SmellReport()
        java_file = self.java_parser.parse_file(file_path)
        report.total_files = 1
        self._analyze_java_file(java_file, str(file_path), report)
        return report

    def _identify_test_files(self, directory: Path) -> None:
        """Identify test files in the codebase."""
        self._test_files.clear()
        # Java test patterns
        for pattern in ("**/test/**/*.java", "**/src/test/**/*.java", "**/*Test.java", "**/*Tests.java"):
            for path in directory.glob(pattern):
                self._test_files.add(str(path.relative_to(directory)))

    def _analyze_java_file(self, java_file: JavaFile, rel_path: str, report: SmellReport) -> None:
        """Analyze a parsed Java file for smells."""
        # Skip test files
        if any(p in rel_path for p in ("test/", "Test.java", "Tests.java")):
            return

        # File-level smells
        if java_file.line_count > self.thresholds.long_file_lines:
            report.add_smell(CodeSmell(
                smell_type=SmellType.LONG_FILE,
                severity=SmellSeverity.WARNING,
                message=f"File has {java_file.line_count} lines (threshold: {self.thresholds.long_file_lines})",
                file_path=rel_path,
                line_start=1,
                line_end=java_file.line_count,
                entity_name=Path(rel_path).stem,
                suggestion="Consider splitting into multiple smaller classes",
                metrics={"line_count": java_file.line_count},
            ))

        # Check for missing tests
        self._check_missing_tests(java_file, rel_path, report)

        # Class-level smells
        for cls in java_file.all_classes:
            self._analyze_java_class(cls, rel_path, report)

    def _check_missing_tests(self, java_file: JavaFile, rel_path: str, report: SmellReport) -> None:
        """Check if a Java file has corresponding tests."""
        # Skip test files themselves
        if any(pattern in rel_path for pattern in ("test/", "Test.java", "Tests.java")):
            return

        # Skip non-source files
        if any(pattern in rel_path for pattern in ("generated/", "build/")):
            return

        # Check if there's a corresponding test file
        base_name = Path(rel_path).stem
        has_test = any(base_name in test_file for test_file in self._test_files)

        if not has_test and java_file.all_classes:
            report.add_smell(
                CodeSmell(
                    smell_type=SmellType.MISSING_TESTS,
                    severity=SmellSeverity.INFO,
                    message="No corresponding test file found",
                    file_path=rel_path,
                    line_start=1,
                    line_end=1,
                    entity_name=Path(rel_path).name,
                    suggestion=f"Add tests in src/test/java/.../{base_name}Test.java",
                    metrics={"class_count": len(java_file.all_classes)},
                )
            )

    def _analyze_java_class(self, cls: JavaClass, rel_path: str, report: SmellReport) -> None:
        """Analyze a Java class for smells."""
        # God class
        method_count = len(cls.methods)
        line_count = cls.line_end - cls.line_start + 1

        if method_count > self.thresholds.god_class_method_count:
            report.add_smell(CodeSmell(
                smell_type=SmellType.GOD_CLASS,
                severity=SmellSeverity.ERROR,
                message=f"Class has {method_count} methods (threshold: {self.thresholds.god_class_method_count})",
                file_path=rel_path,
                line_start=cls.line_start,
                line_end=cls.line_end,
                entity_name=cls.name,
                suggestion="Extract responsibilities into separate classes following Single Responsibility Principle",
                metrics={"method_count": method_count, "line_count": line_count},
            ))
        elif line_count > self.thresholds.god_class_line_count:
            report.add_smell(CodeSmell(
                smell_type=SmellType.GOD_CLASS,
                severity=SmellSeverity.WARNING,
                message=f"Class has {line_count} lines (threshold: {self.thresholds.god_class_line_count})",
                file_path=rel_path,
                line_start=cls.line_start,
                line_end=cls.line_end,
                entity_name=cls.name,
                suggestion="Consider breaking up this large class",
                metrics={"method_count": method_count, "line_count": line_count},
            ))

        # High coupling (many interfaces)
        coupling = len(cls.interfaces) + (1 if cls.superclass else 0)
        if coupling > self.thresholds.high_coupling_threshold:
            report.add_smell(CodeSmell(
                smell_type=SmellType.HIGH_COUPLING,
                severity=SmellSeverity.WARNING,
                message=f"Class implements/extends {coupling} types (threshold: {self.thresholds.high_coupling_threshold})",
                file_path=rel_path,
                line_start=cls.line_start,
                line_end=cls.line_end,
                entity_name=cls.name,
                suggestion="Consider using composition over inheritance",
                metrics={"coupling": coupling},
            ))

        # Method-level smells
        for method in cls.methods:
            self._analyze_java_method(method, cls.name, rel_path, report)

    def _analyze_java_method(self, method: JavaMethod, class_name: str, rel_path: str, report: SmellReport) -> None:
        """Analyze a Java method for smells."""
        # Long method
        line_count = method.line_end - method.line_start + 1
        if line_count > self.thresholds.long_method_lines:
            report.add_smell(CodeSmell(
                smell_type=SmellType.LONG_METHOD,
                severity=SmellSeverity.WARNING,
                message=f"Method has {line_count} lines (threshold: {self.thresholds.long_method_lines})",
                file_path=rel_path,
                line_start=method.line_start,
                line_end=method.line_end,
                entity_name=f"{class_name}.{method.name}",
                suggestion="Extract method into smaller helper methods",
                metrics={"line_count": line_count},
            ))

        # Too many parameters
        param_count = len(method.parameters)
        if param_count > self.thresholds.too_many_params:
            report.add_smell(CodeSmell(
                smell_type=SmellType.TOO_MANY_PARAMS,
                severity=SmellSeverity.WARNING,
                message=f"Method has {param_count} parameters (threshold: {self.thresholds.too_many_params})",
                file_path=rel_path,
                line_start=method.line_start,
                line_end=method.line_end,
                entity_name=f"{class_name}.{method.name}",
                suggestion="Consider using a parameter object or builder pattern",
                metrics={"param_count": param_count},
            ))
