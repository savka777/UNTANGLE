"""Research Agent — Web search and documentation lookup for refactoring support."""

import hashlib
import os
from datetime import datetime, timezone

from src.knowledge.graph import KnowledgeGraph
from src.knowledge.models import Learning, ResearchResult
from src.llm.client import LLMClient
from src.logging.logger import Logger


RESEARCH_SYSTEM = """You are a software engineering research assistant.
Your job is to find accurate, actionable information about programming concepts,
frameworks, APIs, and best practices.

When providing information:
1. Be specific and cite sources when possible
2. Include code examples when relevant
3. Focus on practical, implementable solutions
4. Note any caveats or version-specific considerations"""

RESEARCH_PROMPT = """Research the following topic and provide actionable findings.

## Query
{query}

## Context
{context}

---

Respond with JSON in this exact format:
{{
  "findings": [
    "Key finding 1 with specific details",
    "Key finding 2 with specific details",
    ...
  ],
  "sources": [
    "Official documentation reference",
    "Stack Overflow or community reference",
    ...
  ],
  "code_examples": [
    "```language\\ncode example 1\\n```",
    "```language\\ncode example 2\\n```"
  ],
  "confidence": "high|medium|low"
}}

Provide 3-5 findings, relevant sources (even if conceptual), and 1-2 code examples if applicable.
Set confidence based on how certain you are of the accuracy."""


TAVILY_RESEARCH_PROMPT = """Based on these web search results, extract the most relevant information.

## Original Query
{query}

## Context
{context}

## Search Results
{search_results}

---

Respond with JSON in this exact format:
{{
  "findings": [
    "Key finding 1 extracted from search results",
    "Key finding 2 extracted from search results",
    ...
  ],
  "sources": [
    "URL or source 1",
    "URL or source 2",
    ...
  ],
  "code_examples": [
    "```language\\ncode example 1\\n```"
  ],
  "confidence": "high|medium|low"
}}

Extract only verified information from the search results. Include source URLs."""


class ResearcherAgent:
    """Web search and documentation lookup for refactoring support.

    When the refactoring agent encounters something it doesn't know:
    - Look up language/framework documentation
    - Search for best practices
    - Cache results to avoid repeated lookups
    """

    def __init__(
        self,
        llm_client: LLMClient,
        knowledge_graph: KnowledgeGraph,
        logger: Logger | None = None,
    ) -> None:
        self.llm = llm_client
        self.kg = knowledge_graph
        self.logger = logger or Logger(name="researcher-agent")
        self._tavily_client = None
        self._tavily_available: bool | None = None

    def _get_tavily_client(self):
        """Lazy-load Tavily client if API key is available."""
        if self._tavily_available is False:
            return None

        if self._tavily_client is None:
            tavily_key = os.environ.get("TAVILY_API_KEY")
            if not tavily_key:
                self.logger.info("TAVILY_API_KEY not set, using LLM fallback for research")
                self._tavily_available = False
                return None

            try:
                from tavily import TavilyClient

                self._tavily_client = TavilyClient(api_key=tavily_key)
                self._tavily_available = True
                self.logger.info("Tavily client initialized")
            except ImportError:
                self.logger.warning(
                    "tavily-python not installed, using LLM fallback for research"
                )
                self._tavily_available = False
                return None
            except Exception as e:
                self.logger.warning(f"Failed to initialize Tavily: {e}")
                self._tavily_available = False
                return None

        return self._tavily_client

    def _cache_key(self, query: str, context: str = "") -> str:
        """Generate a cache key for a research query."""
        combined = f"{query.lower().strip()}|{context.lower().strip()}"
        return hashlib.sha256(combined.encode()).hexdigest()[:16]

    def get_cached(self, query: str, context: str = "") -> ResearchResult | None:
        """Check if we've already researched this topic.

        Looks for a Learning with category="research" and matching cache key.
        """
        cache_key = self._cache_key(query, context)

        for learning in self.kg.all_learnings:
            if learning.category == "research":
                # Check if this learning has our cache key in its source
                if f"cache:{cache_key}" in learning.source:
                    # Parse the cached result from content
                    try:
                        import json

                        data = json.loads(learning.content)
                        return ResearchResult(
                            query=data.get("query", query),
                            context=data.get("context", context),
                            findings=data.get("findings", []),
                            sources=data.get("sources", []),
                            code_examples=data.get("code_examples", []),
                            confidence=data.get("confidence", "medium"),
                            cached_at=learning.timestamp,
                        )
                    except (json.JSONDecodeError, KeyError):
                        continue
        return None

    def cache_result(self, result: ResearchResult) -> None:
        """Cache research result as Learning in knowledge graph."""
        import json

        cache_key = self._cache_key(result.query, result.context)

        # Store as JSON in learning content
        content = json.dumps(
            {
                "query": result.query,
                "context": result.context,
                "findings": result.findings,
                "sources": result.sources,
                "code_examples": result.code_examples,
                "confidence": result.confidence,
            }
        )

        learning = Learning(
            category="research",
            content=content,
            source=f"researcher_agent|cache:{cache_key}",
            confidence={"high": 1.0, "medium": 0.7, "low": 0.5}.get(result.confidence, 0.7),
        )
        self.kg.add_learning(learning)
        self.logger.debug(f"Cached research result for query: {result.query[:50]}...")

    async def _search_tavily(self, query: str, context: str) -> dict | None:
        """Perform web search via Tavily API."""
        client = self._get_tavily_client()
        if not client:
            return None

        try:
            # Enhance query with context
            search_query = query
            if context:
                search_query = f"{query} {context[:100]}"

            self.logger.info(f"Searching Tavily: {search_query[:80]}...")

            response = client.search(
                query=search_query,
                search_depth="advanced",
                max_results=5,
                include_answer=True,
            )

            return response
        except Exception as e:
            self.logger.warning(f"Tavily search failed: {e}")
            return None

    async def _research_with_tavily(
        self, query: str, context: str, search_results: dict
    ) -> ResearchResult:
        """Process Tavily search results with LLM."""
        # Format search results for LLM
        results_text = ""
        sources = []

        if search_results.get("answer"):
            results_text += f"**Direct Answer**: {search_results['answer']}\n\n"

        for i, result in enumerate(search_results.get("results", [])[:5], 1):
            title = result.get("title", "Untitled")
            content = result.get("content", "")[:500]
            url = result.get("url", "")
            results_text += f"### Result {i}: {title}\n{content}\nSource: {url}\n\n"
            if url:
                sources.append(url)

        # Use LLM to extract structured findings
        prompt = TAVILY_RESEARCH_PROMPT.format(
            query=query,
            context=context,
            search_results=results_text,
        )

        response = self.llm.generate_json(
            prompt=prompt,
            system_instruction=RESEARCH_SYSTEM,
            thinking_level="low",
        )

        return ResearchResult(
            query=query,
            context=context,
            findings=response.get("findings", []),
            sources=response.get("sources", sources),
            code_examples=response.get("code_examples", []),
            confidence=response.get("confidence", "medium"),
        )

    async def _research_with_llm(self, query: str, context: str) -> ResearchResult:
        """Fall back to LLM knowledge when Tavily is unavailable."""
        self.logger.info(f"Using LLM fallback for research: {query[:60]}...")

        prompt = RESEARCH_PROMPT.format(
            query=query,
            context=context or "No additional context provided.",
        )

        try:
            response = self.llm.generate_json(
                prompt=prompt,
                system_instruction=RESEARCH_SYSTEM,
                thinking_level="high",  # Use high thinking for knowledge recall
            )
        except Exception as e:
            self.logger.error(f"LLM fallback failed: {e}")
            # Return minimal result on error
            return ResearchResult(
                query=query,
                context=context,
                findings=[f"Research failed: {str(e)}. The agent will proceed with its existing knowledge."],
                sources=["Error during LLM lookup"],
                code_examples=[],
                confidence="low",
            )

        return ResearchResult(
            query=query,
            context=context,
            findings=response.get("findings", []),
            sources=response.get("sources", ["LLM knowledge base"]),
            code_examples=response.get("code_examples", []),
            confidence=response.get("confidence", "medium"),
        )

    async def research(self, query: str, context: str = "") -> ResearchResult:
        """Main entry point — research a topic and return findings.

        First checks cache, then tries Tavily web search, falls back to LLM knowledge.

        Args:
            query: The research question or topic.
            context: Additional context (e.g., language, framework, current code).

        Returns:
            Structured research result with findings, sources, and examples.
        """
        self.logger.info(f"Researching: {query[:60]}...")

        try:
            # Check cache first
            cached = self.get_cached(query, context)
            if cached:
                self.logger.info("Found cached research result")
                return cached

            # Try Tavily web search
            search_results = await self._search_tavily(query, context)
            if search_results and search_results.get("results"):
                result = await self._research_with_tavily(query, context, search_results)
            else:
                # Fall back to LLM knowledge
                result = await self._research_with_llm(query, context)

            # Cache the result
            self.cache_result(result)
        except Exception as e:
            self.logger.error(f"Research failed with error: {e}")
            # Return minimal result on any error
            return ResearchResult(
                query=query,
                context=context,
                findings=[f"Research encountered an error: {str(e)}"],
                sources=[],
                code_examples=[],
                confidence="low",
            )

        return result

    async def lookup_docs(self, topic: str, language: str) -> str:
        """Look up official documentation for a language/framework concept.

        Convenience wrapper around research() that formats the query appropriately.

        Args:
            topic: The concept or API to look up (e.g., "Spring annotations").
            language: Programming language (e.g., "java", "python").

        Returns:
            Formatted string with documentation summary.
        """
        query = f"{topic} official documentation"
        context = f"Language: {language}. Looking for official documentation and usage examples."

        result = await self.research(query, context)

        # Format as readable string
        lines = [f"## {topic} ({language})"]
        lines.append("")
        for finding in result.findings:
            lines.append(f"- {finding}")
        if result.code_examples:
            lines.append("")
            lines.append("### Examples")
            for example in result.code_examples:
                lines.append(example)
        if result.sources:
            lines.append("")
            lines.append("### Sources")
            for source in result.sources:
                lines.append(f"- {source}")

        return "\n".join(lines)

    async def search_best_practices(self, pattern: str) -> list[str]:
        """Search for best practices related to a refactoring pattern.

        Args:
            pattern: The refactoring pattern (e.g., "extract method", "introduce parameter object").

        Returns:
            List of best practice recommendations.
        """
        query = f"best practices for {pattern} refactoring"
        context = "Looking for software engineering best practices, common pitfalls, and recommended approaches."

        result = await self.research(query, context)
        return result.findings
