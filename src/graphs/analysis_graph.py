"""LangGraph workflow for codebase analysis."""

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any

from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages

from src.analyzer.dependency_analyzer import DependencyAnalyzer
from src.analyzer.java_parser import JavaParser
from src.analyzer.smell_detector import SmellDetector
from src.graphs.state import AnalysisState
from src.knowledge.graph import KnowledgeGraph
from src.knowledge.models import CodeEntity


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def detect_project_language(repo_path: str) -> str:
    """Detect if the project is a Java project.

    Returns: "java" or "unknown"
    """
    path = Path(repo_path)

    # Check for Java indicators
    java_indicators = ["pom.xml", "build.gradle", "build.gradle.kts"]
    for indicator in java_indicators:
        if (path / indicator).exists():
            return "java"

    # Fall back to counting source files
    java_count = len(list(path.rglob("*.java")))

    if java_count > 0:
        return "java"

    return "unknown"


# --- Node Functions ---


def scan_files(state: AnalysisState) -> dict[str, Any]:
    """Enumerate all Java source files in the repository."""
    repo_path = state.get("repo_path", "")
    if not repo_path:
        return {"errors": ["No repo_path in state"]}

    # Detect language
    language = detect_project_language(repo_path)

    parser = JavaParser()
    file_list = [str(p) for p in parser.iter_java_files(repo_path)]

    return {
        "file_list": file_list,
        "total_files": len(file_list),
        "files_analyzed": 0,
        "entities": [],
        "smells": [],
        "errors": [],
        "language": language,
    }


def parse_files(state: AnalysisState) -> dict[str, Any]:
    """Parse all Java source files and extract entities."""
    repo_path = state.get("repo_path", "")
    file_list = state.get("file_list", [])

    if not file_list:
        return {"errors": state.get("errors", []) + ["No files to parse"]}

    entities: list[dict] = []
    errors: list[str] = state.get("errors", [])
    files_analyzed = 0

    java_parser = JavaParser()

    for file_path in file_list:
        try:
            rel_path = str(Path(file_path).relative_to(repo_path))

            if file_path.endswith(".java"):
                # Parse Java file
                java_file = java_parser.parse_file(file_path)

                # Create file entity
                file_entity = CodeEntity(
                    path=rel_path,
                    entity_type="file",
                    name=Path(rel_path).stem,
                    language="java",
                    line_count=java_file.line_count,
                    method_count=java_file.total_method_count,
                )
                entities.append(file_entity.model_dump())

                # Create class entities
                for cls in java_file.all_classes:
                    class_entity = CodeEntity(
                        path=rel_path,
                        entity_type="interface" if cls.is_interface else "class",
                        name=cls.name,
                        language="java",
                        line_count=cls.line_end - cls.line_start + 1,
                        method_count=len(cls.methods),
                        dependencies=[cls.superclass] if cls.superclass else [],
                    )
                    class_entity.dependencies.extend(cls.interfaces)
                    entities.append(class_entity.model_dump())

            files_analyzed += 1

        except Exception as e:
            errors.append(f"Failed to parse {file_path}: {str(e)}")

    return {
        "entities": entities,
        "files_analyzed": files_analyzed,
        "errors": errors,
    }


def analyze_dependencies(state: AnalysisState) -> dict[str, Any]:
    """Build dependency graph from parsed entities."""
    repo_path = state.get("repo_path", "")
    if not repo_path:
        return {"errors": state.get("errors", []) + ["No repo_path"]}

    analyzer = DependencyAnalyzer()

    try:
        report = analyzer.analyze_directory(repo_path)

        # Extract dependency map
        dependencies: dict[str, list[str]] = {}
        for entity_id, info in report.entities.items():
            dependencies[entity_id] = info.dependencies

        # Update entities with dependency info
        entities = state.get("entities", [])
        for entity in entities:
            entity_key = f"{entity['entity_type']}:{entity['name']}"
            if entity_key in report.entities:
                info = report.entities[entity_key]
                entity["dependencies"] = info.dependencies
                entity["dependents"] = info.dependents
                entity["complexity_score"] = info.isolation_score

        return {
            "dependencies": dependencies,
            "entities": entities,
        }

    except Exception as e:
        return {"errors": state.get("errors", []) + [f"Dependency analysis failed: {e}"]}


def detect_smells(state: AnalysisState) -> dict[str, Any]:
    """Detect code smells in the codebase."""
    repo_path = state.get("repo_path", "")
    if not repo_path:
        return {"errors": state.get("errors", []) + ["No repo_path"]}

    detector = SmellDetector()

    try:
        report = detector.analyze_directory(repo_path)

        # Convert smells to dicts
        smells = [smell.to_dict() for smell in report.smells]

        # Update entities with smell info
        entities = state.get("entities", [])
        smell_by_entity: dict[str, list[str]] = {}

        for smell in report.smells:
            entity_name = smell.entity_name
            if entity_name not in smell_by_entity:
                smell_by_entity[entity_name] = []
            smell_by_entity[entity_name].append(smell.smell_type.value)

        for entity in entities:
            if entity["name"] in smell_by_entity:
                entity["smells"] = smell_by_entity[entity["name"]]

        return {
            "smells": smells,
            "entities": entities,
        }

    except Exception as e:
        return {"errors": state.get("errors", []) + [f"Smell detection failed: {e}"]}


def generate_summary(state: AnalysisState) -> dict[str, Any]:
    """Generate analysis summary and identify refactoring opportunities."""
    entities = state.get("entities", [])
    smells = state.get("smells", [])
    total_files = state.get("total_files", 0)
    files_analyzed = state.get("files_analyzed", 0)

    # Count by type
    file_count = sum(1 for e in entities if e.get("entity_type") == "file")
    class_count = sum(1 for e in entities if e.get("entity_type") == "class")
    module_count = sum(1 for e in entities if e.get("entity_type") == "module")

    # Count smells by severity
    smell_counts = {"error": 0, "warning": 0, "info": 0}
    for smell in smells:
        sev = smell.get("severity", "info")
        smell_counts[sev] = smell_counts.get(sev, 0) + 1

    # Identify refactoring opportunities (entities with smells, sorted by severity)
    entities_with_smells = [e for e in entities if e.get("smells")]

    # Score entities: more smells and higher isolation = better candidate
    def opportunity_score(entity: dict) -> float:
        smell_count = len(entity.get("smells", []))
        isolation = entity.get("complexity_score") or 0.5  # Handle None
        return smell_count * isolation

    entities_with_smells.sort(key=opportunity_score, reverse=True)

    refactoring_opportunities = []
    for entity in entities_with_smells[:20]:  # Top 20
        refactoring_opportunities.append({
            "entity_name": entity["name"],
            "entity_type": entity["entity_type"],
            "path": entity["path"],
            "smells": entity.get("smells", []),
            "isolation_score": entity.get("complexity_score") or 0.5,
            "priority": opportunity_score(entity),
        })

    # Build summary text
    summary_lines = [
        f"# Analysis Summary",
        f"",
        f"**Files analyzed**: {files_analyzed}/{total_files}",
        f"**Classes found**: {class_count}",
        f"**Modules found**: {module_count}",
        f"",
        f"## Code Smells",
        f"- **Errors**: {smell_counts['error']}",
        f"- **Warnings**: {smell_counts['warning']}",
        f"- **Info**: {smell_counts['info']}",
        f"",
        f"## Top Refactoring Opportunities",
    ]

    for i, opp in enumerate(refactoring_opportunities[:10], 1):
        summary_lines.append(
            f"{i}. **{opp['entity_name']}** ({opp['entity_type']}) - "
            f"{', '.join(opp['smells'])} [isolation: {opp['isolation_score']:.2f}]"
        )

    return {
        "analysis_summary": "\n".join(summary_lines),
        "refactoring_opportunities": refactoring_opportunities,
    }


def save_to_knowledge_graph(state: AnalysisState) -> dict[str, Any]:
    """Save analysis results to the knowledge graph."""
    repo_path = state.get("repo_path", "")
    if not repo_path:
        return {}

    kg_path = Path(repo_path) / "knowledge_graph.json"

    try:
        kg = KnowledgeGraph(storage_path=str(kg_path))

        # Add entities
        for entity_dict in state.get("entities", []):
            entity = CodeEntity(**entity_dict)
            kg.add_entity(entity)

        # Save
        kg.save()

        return {}

    except Exception as e:
        return {"errors": state.get("errors", []) + [f"Failed to save knowledge graph: {e}"]}


def interpret_analysis(state: AnalysisState) -> dict[str, Any]:
    """Use LLM to interpret analysis results and generate report.

    This is an optional step that requires GOOGLE_API_KEY to be set.
    If the API key is not available, it will skip gracefully.
    """
    import os

    repo_path = state.get("repo_path", "")
    if not repo_path:
        return {}

    # Check if we can run LLM interpretation
    if not os.environ.get("GOOGLE_API_KEY"):
        # Skip LLM interpretation if no API key
        return {}

    try:
        from src.agents.analyzer_agent import AnalyzerAgent
        from src.checkpoint.budget import BudgetTracker
        from src.knowledge.graph import KnowledgeGraph
        from src.llm.client import LLMClient
        from src.logging.logger import Logger

        # Set up dependencies
        kg_path = Path(repo_path) / "knowledge_graph.json"
        kg = KnowledgeGraph(storage_path=str(kg_path))
        budget = BudgetTracker()
        logger = Logger(name="analyzer-agent")
        llm = LLMClient(budget_tracker=budget, logger=logger, agent_name="analyzer")

        # Run analysis interpretation
        agent = AnalyzerAgent(llm_client=llm, knowledge_graph=kg, logger=logger)

        # Run async method in sync context
        interpretation, report = asyncio.get_event_loop().run_until_complete(
            agent.run(state, workspace_path=repo_path)
        )

        # Track token usage
        tokens_used = state.get("tokens_used", 0) + budget.total_tokens
        cost_usd = state.get("cost_usd", 0.0) + budget.total_cost

        return {
            "tokens_used": tokens_used,
            "cost_usd": cost_usd,
        }

    except Exception as e:
        # Don't fail the whole analysis if interpretation fails
        return {"errors": state.get("errors", []) + [f"Analysis interpretation failed: {e}"]}


# --- Graph Builder ---


def build_analysis_graph() -> StateGraph:
    """Build the analysis workflow graph."""

    # Create graph with AnalysisState
    graph = StateGraph(AnalysisState)

    # Add nodes
    graph.add_node("scan_files", scan_files)
    graph.add_node("parse_files", parse_files)
    graph.add_node("analyze_dependencies", analyze_dependencies)
    graph.add_node("detect_smells", detect_smells)
    graph.add_node("generate_summary", generate_summary)
    graph.add_node("save_to_knowledge_graph", save_to_knowledge_graph)
    graph.add_node("interpret_analysis", interpret_analysis)

    # Define edges (linear flow)
    graph.set_entry_point("scan_files")
    graph.add_edge("scan_files", "parse_files")
    graph.add_edge("parse_files", "analyze_dependencies")
    graph.add_edge("analyze_dependencies", "detect_smells")
    graph.add_edge("detect_smells", "generate_summary")
    graph.add_edge("generate_summary", "save_to_knowledge_graph")
    graph.add_edge("save_to_knowledge_graph", "interpret_analysis")
    graph.add_edge("interpret_analysis", END)

    return graph


def create_analysis_workflow():
    """Create a compiled analysis workflow."""
    graph = build_analysis_graph()
    return graph.compile()


# --- Runner ---


def run_analysis(repo_path: str, workspace_id: str | None = None) -> AnalysisState:
    """Run the analysis workflow on a repository.

    Args:
        repo_path: Path to the repository to analyze
        workspace_id: Optional workspace ID for tracking

    Returns:
        Final analysis state with results
    """
    workflow = create_analysis_workflow()

    initial_state: AnalysisState = {
        "workspace_id": workspace_id or "",
        "repo_path": repo_path,
        "files_analyzed": 0,
        "total_files": 0,
        "file_list": [],
        "entities": [],
        "dependencies": {},
        "smells": [],
        "complexity_scores": {},
        "analysis_summary": "",
        "refactoring_opportunities": [],
        "tokens_used": 0,
        "cost_usd": 0.0,
        "errors": [],
    }

    # Run the workflow
    final_state = workflow.invoke(initial_state)

    return final_state
