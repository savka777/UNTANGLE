"""Dependency analysis for Java codebases."""

from dataclasses import dataclass, field
from pathlib import Path

import networkx as nx

from src.analyzer.java_parser import JavaFile, JavaParser


@dataclass
class DependencyInfo:
    """Information about dependencies for an entity."""

    entity_id: str
    entity_name: str
    entity_type: str  # file, class, interface
    path: str

    # Direct dependencies (this entity depends on these)
    dependencies: list[str] = field(default_factory=list)

    # Reverse dependencies (these depend on this entity)
    dependents: list[str] = field(default_factory=list)

    # Metrics
    dependency_count: int = 0
    dependent_count: int = 0
    blast_radius: int = 0  # Total entities affected if this changes
    isolation_score: float = 0.0  # 0-1, higher = more isolated/safer to change


@dataclass
class CircularDependency:
    """Represents a circular dependency chain."""

    entities: list[str]  # Entity IDs in the cycle
    cycle_length: int


@dataclass
class DependencyReport:
    """Full dependency analysis report."""

    total_files: int = 0
    total_classes: int = 0
    total_modules: int = 0  # Kept for compatibility (always 0 for Java)

    # Dependency graph edges: source -> [targets]
    file_dependencies: dict[str, list[str]] = field(default_factory=dict)
    class_dependencies: dict[str, list[str]] = field(default_factory=dict)

    # Entity info
    entities: dict[str, DependencyInfo] = field(default_factory=dict)

    # Problem areas
    circular_dependencies: list[CircularDependency] = field(default_factory=list)
    highly_coupled: list[str] = field(default_factory=list)  # Entity IDs with high coupling
    orphaned: list[str] = field(default_factory=list)  # Entities with no dependents


class DependencyAnalyzer:
    """Analyzes dependencies in a Java codebase."""

    def __init__(self) -> None:
        self.parser = JavaParser()
        self._file_graph = nx.DiGraph()
        self._class_graph = nx.DiGraph()
        self._parsed_files: dict[str, JavaFile] = {}

        # Maps for name resolution
        self._class_to_file: dict[str, str] = {}  # class name -> file path

    def analyze_directory(self, directory: str | Path) -> DependencyReport:
        """Analyze all Java files in a directory."""
        dir_path = Path(directory)
        report = DependencyReport()

        # Phase 1: Parse all files
        for file_path in self.parser.iter_java_files(dir_path):
            try:
                java_file = self.parser.parse_file(file_path)
                rel_path = str(file_path.relative_to(dir_path))
                self._parsed_files[rel_path] = java_file
                report.total_files += 1
            except Exception as e:
                print(f"Warning: Failed to parse {file_path}: {e}")

        # Phase 2: Build name maps
        self._build_name_maps()

        # Phase 3: Build dependency graphs
        self._build_file_dependency_graph()
        self._build_class_dependency_graph()

        # Phase 4: Compute metrics
        report.file_dependencies = {
            node: list(self._file_graph.successors(node))
            for node in self._file_graph.nodes()
        }
        report.class_dependencies = {
            node: list(self._class_graph.successors(node))
            for node in self._class_graph.nodes()
        }

        # Count classes
        for java_file in self._parsed_files.values():
            report.total_classes += len(java_file.all_classes)

        # Build entity info
        self._compute_entity_info(report)

        # Find circular dependencies
        report.circular_dependencies = self._find_circular_dependencies()

        # Find highly coupled entities (top 10% by dependency count)
        all_deps = [
            (eid, info.dependency_count + info.dependent_count)
            for eid, info in report.entities.items()
        ]
        all_deps.sort(key=lambda x: x[1], reverse=True)
        threshold_idx = max(1, len(all_deps) // 10)
        report.highly_coupled = [eid for eid, _ in all_deps[:threshold_idx]]

        # Find orphaned entities (no dependents, not entry points)
        report.orphaned = [
            eid
            for eid, info in report.entities.items()
            if info.dependent_count == 0
            and info.entity_type == "class"
            and not self._is_likely_entry_point(info)
        ]

        return report

    def _build_name_maps(self) -> None:
        """Build maps from class names to their file paths."""
        for file_path, java_file in self._parsed_files.items():
            for cls in java_file.all_classes:
                self._class_to_file[cls.name] = file_path
                # Also store with package prefix if available
                if java_file.package:
                    full_name = f"{java_file.package}.{cls.name}"
                    self._class_to_file[full_name] = file_path

    def _build_file_dependency_graph(self) -> None:
        """Build dependency graph at the file level."""
        for file_path, java_file in self._parsed_files.items():
            self._file_graph.add_node(file_path)

            # Imports create file dependencies
            for imp in java_file.imports:
                # Try to resolve import to a file in the codebase
                # Remove wildcard imports
                if imp.endswith(".*"):
                    continue

                # Get the class name from import
                class_name = imp.split(".")[-1]
                if class_name in self._class_to_file:
                    target_file = self._class_to_file[class_name]
                    if target_file != file_path:
                        self._file_graph.add_edge(file_path, target_file)

    def _build_class_dependency_graph(self) -> None:
        """Build dependency graph at the class level."""
        for file_path, java_file in self._parsed_files.items():
            # Process all classes (including inner classes)
            for cls in java_file.all_classes:
                self._add_class_dependencies(cls, file_path, java_file.package)

    def _add_class_dependencies(
        self, cls, file_path: str, package: str | None = None
    ) -> None:
        """Add dependencies for a class to the graph."""
        class_name = cls.name
        full_name = f"{package}.{class_name}" if package else class_name
        self._class_graph.add_node(class_name, file=file_path, full_name=full_name)

        # Superclass dependency
        if cls.superclass and cls.superclass not in ("Object", "java.lang.Object"):
            self._class_graph.add_edge(class_name, cls.superclass)

        # Interface dependencies
        for interface in cls.interfaces:
            self._class_graph.add_edge(class_name, interface)

    def _compute_entity_info(self, report: DependencyReport) -> None:
        """Compute detailed info for each entity."""
        # File entities
        for file_path in self._file_graph.nodes():
            deps = list(self._file_graph.successors(file_path))
            dependents = list(self._file_graph.predecessors(file_path))
            blast_radius = self._compute_blast_radius(self._file_graph, file_path)

            info = DependencyInfo(
                entity_id=f"file:{file_path}",
                entity_name=Path(file_path).stem,
                entity_type="file",
                path=file_path,
                dependencies=deps,
                dependents=dependents,
                dependency_count=len(deps),
                dependent_count=len(dependents),
                blast_radius=blast_radius,
                isolation_score=self._compute_isolation_score(
                    len(deps), len(dependents), blast_radius
                ),
            )
            report.entities[info.entity_id] = info

        # Class entities
        for class_name in self._class_graph.nodes():
            deps = list(self._class_graph.successors(class_name))
            dependents = list(self._class_graph.predecessors(class_name))
            blast_radius = self._compute_blast_radius(self._class_graph, class_name)
            file_path = self._class_to_file.get(class_name, "")

            info = DependencyInfo(
                entity_id=f"class:{class_name}",
                entity_name=class_name,
                entity_type="class",
                path=file_path,
                dependencies=deps,
                dependents=dependents,
                dependency_count=len(deps),
                dependent_count=len(dependents),
                blast_radius=blast_radius,
                isolation_score=self._compute_isolation_score(
                    len(deps), len(dependents), blast_radius
                ),
            )
            report.entities[info.entity_id] = info

    def _compute_blast_radius(self, graph: nx.DiGraph, node: str) -> int:
        """Compute how many entities would be affected by a change."""
        if node not in graph:
            return 0
        # All nodes reachable from predecessors (reverse direction)
        try:
            affected = set()
            for pred in graph.predecessors(node):
                affected.add(pred)
                affected.update(nx.ancestors(graph, pred))
            return len(affected)
        except nx.NetworkXError:
            return 0

    def _compute_isolation_score(
        self, dep_count: int, dependent_count: int, blast_radius: int
    ) -> float:
        """Compute isolation score (0-1, higher = safer to change)."""
        # Score decreases with more dependencies and higher blast radius
        # An isolated entity has score 1.0
        if dep_count == 0 and dependent_count == 0:
            return 1.0

        # Penalize based on coupling
        coupling_penalty = min(1.0, (dep_count + dependent_count) / 20)
        blast_penalty = min(1.0, blast_radius / 50)

        score = 1.0 - (coupling_penalty * 0.4 + blast_penalty * 0.6)
        return max(0.0, round(score, 3))

    def _find_circular_dependencies(self) -> list[CircularDependency]:
        """Find all circular dependencies in the class graph."""
        cycles = []
        try:
            simple_cycles = list(nx.simple_cycles(self._class_graph))
            for cycle in simple_cycles:
                cycles.append(
                    CircularDependency(
                        entities=[f"class:{c}" for c in cycle],
                        cycle_length=len(cycle),
                    )
                )
        except nx.NetworkXError:
            pass
        return cycles

    def _is_likely_entry_point(self, info: DependencyInfo) -> bool:
        """Check if an entity is likely an entry point (controller, service, etc)."""
        name = info.entity_name.lower()
        return any(
            pattern in name
            for pattern in ["controller", "service", "main", "application", "config", "test"]
        )

    def get_refactoring_candidates(
        self, report: DependencyReport, max_results: int = 10
    ) -> list[DependencyInfo]:
        """Get entities that are good candidates for refactoring.

        Prioritizes entities with:
        - High isolation score (safe to change)
        - Some dependents (useful changes)
        - Not too many dependencies (manageable scope)
        """
        candidates = []
        for entity_id, info in report.entities.items():
            if info.entity_type != "class":
                continue
            if info.isolation_score < 0.3:
                continue  # Too risky
            if info.dependent_count == 0:
                continue  # No impact

            # Score: balance isolation with impact
            score = info.isolation_score * 0.6 + min(1.0, info.dependent_count / 5) * 0.4
            candidates.append((score, info))

        candidates.sort(key=lambda x: x[0], reverse=True)
        return [info for _, info in candidates[:max_results]]
