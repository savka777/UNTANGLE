"""Research tools for UNTANGLE agents — web search and documentation lookup."""

import asyncio
from pathlib import Path

from langchain_core.tools import tool


def _get_researcher(workspace_path: str):
    """Create a ResearcherAgent instance for the given workspace.

    Uses lazy imports to avoid circular import issues.
    """
    # Lazy imports to break circular dependency
    from src.agents.researcher_agent import ResearcherAgent
    from src.checkpoint.budget import BudgetTracker
    from src.knowledge.graph import KnowledgeGraph
    from src.llm.client import LLMClient
    from src.logging.logger import Logger

    kg_path = Path(workspace_path) / "knowledge_graph.json"
    kg = KnowledgeGraph(storage_path=str(kg_path))

    # Use shared budget tracker if available, otherwise create new one
    budget = BudgetTracker()
    logger = Logger(name="research-tool")
    llm = LLMClient(budget_tracker=budget, logger=logger, agent_name="researcher")

    return ResearcherAgent(llm_client=llm, knowledge_graph=kg, logger=logger)


def _run_async(coro):
    """Run async coroutine safely in sync context.

    Handles both cases:
    - No event loop running: create new loop
    - Event loop already running (LangGraph): use nest_asyncio or run in thread
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        # No loop running - create new one
        return asyncio.run(coro)

    # Loop already running - we need to run in a new thread
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor() as pool:
        future = pool.submit(asyncio.run, coro)
        return future.result()


@tool
def research_topic(workspace_path: str, query: str, context: str = "") -> str:
    """Research a topic using web search and LLM knowledge.

    Use this tool when you need to look up:
    - Language/framework documentation
    - Best practices for a refactoring pattern
    - API usage examples
    - How to implement a specific feature

    Args:
        workspace_path: Path to the workspace (for knowledge graph caching).
        query: The research question or topic to look up.
        context: Optional additional context (e.g., language, framework, current code situation).

    Returns:
        Formatted string with findings, sources, and code examples.
    """
    try:
        researcher = _get_researcher(workspace_path)

        # Run async research in sync context (handles nested event loops)
        result = _run_async(researcher.research(query, context))

        # Format result as readable string
        lines = [f"## Research: {query}"]
        lines.append("")

        if result.findings:
            lines.append("### Findings")
            for finding in result.findings:
                lines.append(f"- {finding}")
            lines.append("")

        if result.code_examples:
            lines.append("### Code Examples")
            for example in result.code_examples:
                lines.append(example)
            lines.append("")

        if result.sources:
            lines.append("### Sources")
            for source in result.sources:
                lines.append(f"- {source}")
            lines.append("")

        lines.append(f"*Confidence: {result.confidence}*")

        return "\n".join(lines)

    except Exception as e:
        import traceback
        return f"Error researching topic: {e}\n{traceback.format_exc()}"


@tool
def lookup_documentation(
    workspace_path: str, topic: str, language: str = "java"
) -> str:
    """Look up official documentation for a language/framework concept.

    Use this for specific API or language feature lookups.

    Args:
        workspace_path: Path to the workspace.
        topic: The concept or API to look up (e.g., "Spring annotations").
        language: Programming language (e.g., "java", "python").

    Returns:
        Formatted documentation summary with examples.
    """
    try:
        researcher = _get_researcher(workspace_path)

        result = _run_async(researcher.lookup_docs(topic, language))

        return result

    except Exception as e:
        import traceback
        return f"Error looking up documentation: {e}\n{traceback.format_exc()}"


@tool
def search_best_practices(workspace_path: str, pattern: str) -> str:
    """Search for best practices related to a refactoring pattern.

    Use this when deciding how to approach a refactoring task.

    Args:
        workspace_path: Path to the workspace.
        pattern: The refactoring pattern (e.g., "extract method", "split class").

    Returns:
        List of best practice recommendations.
    """
    try:
        researcher = _get_researcher(workspace_path)

        practices = _run_async(researcher.search_best_practices(pattern))

        if not practices:
            return f"No best practices found for '{pattern}'"

        lines = [f"## Best Practices: {pattern}"]
        lines.append("")
        for i, practice in enumerate(practices, 1):
            lines.append(f"{i}. {practice}")

        return "\n".join(lines)

    except Exception as e:
        import traceback
        return f"Error searching best practices: {e}\n{traceback.format_exc()}"
