"""Analysis Agent — LLM-driven interpretation of static analysis results."""

from pathlib import Path
from typing import TYPE_CHECKING

from src.knowledge.graph import KnowledgeGraph
from src.knowledge.models import (
    AnalysisInterpretation,
    Decision,
    Learning,
    RefactoringOpportunity,
)
from src.llm.client import LLMClient
from src.logging.logger import Logger

if TYPE_CHECKING:
    from src.graphs.state import AnalysisState


INTERPRETATION_SYSTEM = """You are an expert software architect analyzing a legacy codebase.
Your job is to interpret static analysis results and provide actionable insights.

Focus on:
1. Understanding what the codebase does (domain, purpose)
2. Identifying the most impactful refactoring opportunities
3. Detecting architectural patterns and anti-patterns
4. Prioritizing work based on risk, impact, and effort

Be specific and actionable. Avoid vague suggestions."""

INTERPRETATION_PROMPT = """Analyze this codebase analysis results and provide a structured interpretation.

## Analysis Summary
{analysis_summary}

## Top Entities with Code Smells (sorted by priority)
{entities_with_smells}

## Dependency Statistics
- Total entities: {total_entities}
- Entities with smells: {smell_count}
- Total smells detected: {total_smells}

## Smell Breakdown
{smell_breakdown}

---

Respond with JSON in this exact format:
{{
  "summary": "2-3 sentence overview of the codebase and its main issues",
  "key_findings": ["finding 1", "finding 2", ...],
  "opportunities": [
    {{
      "entity_id": "id from analysis",
      "entity_path": "file path",
      "priority": 5,
      "smells": ["smell1", "smell2"],
      "suggested_action": "extract_module|split_class|extract_method|add_tests|reduce_coupling",
      "rationale": "why this should be refactored",
      "estimated_risk": "low|medium|high",
      "dependencies_affected": 3
    }}
  ],
  "architectural_observations": ["observation 1", "observation 2", ...],
  "recommendations": ["what to do first", "what to do second", ...]
}}

Prioritize opportunities by:
- Impact: How much will this improve the codebase?
- Risk: How likely is this to break things?
- Isolation: Can this be done independently?

Return 5-10 opportunities, ranked by priority (5 = highest)."""


REPORT_PROMPT = """Generate a human-readable markdown report from this analysis interpretation.

## Interpretation Data
{interpretation_json}

---

Generate a clear, well-formatted markdown report with sections:
1. Executive Summary (2-3 sentences)
2. Key Findings (bullet points)
3. Top Refactoring Opportunities (numbered list with details)
4. Architectural Observations
5. Recommended Action Plan

Keep it concise but actionable. Use markdown formatting (headers, lists, bold)."""


class AnalyzerAgent:
    """LLM-driven interpreter of static analysis results.

    Takes raw analysis output (smells, dependencies, entities) and produces:
    - Intelligent interpretation of what the analysis means
    - Priority-ranked refactoring opportunities with rationale
    - Human-readable analysis report
    - Learnings stored in knowledge graph
    """

    def __init__(
        self,
        llm_client: LLMClient,
        knowledge_graph: KnowledgeGraph,
        logger: Logger | None = None,
    ) -> None:
        self.llm = llm_client
        self.kg = knowledge_graph
        self.logger = logger or Logger(name="analyzer-agent")

    async def interpret_analysis(
        self, analysis_state: "AnalysisState"
    ) -> AnalysisInterpretation:
        """Main entry point — interprets raw analysis and returns structured insights.

        Args:
            analysis_state: The completed analysis state from the analysis workflow.

        Returns:
            Structured interpretation with findings, opportunities, and recommendations.
        """
        self.logger.info("Starting analysis interpretation")

        # Build context from analysis state
        entities = analysis_state.get("entities", [])
        smells = analysis_state.get("smells", [])
        analysis_summary = analysis_state.get("analysis_summary", "No summary available")

        # Get entities with smells, sorted by number of smells
        entities_with_smells = [e for e in entities if e.get("smells")]
        entities_with_smells.sort(key=lambda e: len(e.get("smells", [])), reverse=True)

        # Format top entities for prompt
        top_entities_str = ""
        for i, entity in enumerate(entities_with_smells[:15], 1):
            top_entities_str += (
                f"{i}. **{entity.get('name')}** ({entity.get('entity_type')})\n"
                f"   - Path: {entity.get('path')}\n"
                f"   - Smells: {', '.join(entity.get('smells', []))}\n"
                f"   - Dependencies: {len(entity.get('dependencies', []))}\n"
                f"   - Dependents: {len(entity.get('dependents', []))}\n"
                f"   - Lines: {entity.get('line_count', 0)}\n\n"
            )

        # Build smell breakdown
        smell_counts: dict[str, int] = {}
        for smell in smells:
            smell_type = smell.get("smell_type", "unknown")
            smell_counts[smell_type] = smell_counts.get(smell_type, 0) + 1
        smell_breakdown = "\n".join(
            f"- {smell}: {count}" for smell, count in sorted(smell_counts.items())
        )

        # Build and send prompt
        prompt = INTERPRETATION_PROMPT.format(
            analysis_summary=analysis_summary,
            entities_with_smells=top_entities_str or "No entities with smells detected.",
            total_entities=len(entities),
            smell_count=len(entities_with_smells),
            total_smells=len(smells),
            smell_breakdown=smell_breakdown or "No smells detected.",
        )

        # Use high thinking level for complex reasoning
        response = self.llm.generate_json(
            prompt=prompt,
            system_instruction=INTERPRETATION_SYSTEM,
            thinking_level="high",
        )

        # Parse response into structured model
        opportunities = [
            RefactoringOpportunity(**opp) for opp in response.get("opportunities", [])
        ]

        interpretation = AnalysisInterpretation(
            summary=response.get("summary", ""),
            key_findings=response.get("key_findings", []),
            opportunities=opportunities,
            architectural_observations=response.get("architectural_observations", []),
            recommendations=response.get("recommendations", []),
        )

        self.logger.info(
            f"Interpretation complete: {len(interpretation.opportunities)} opportunities identified"
        )

        return interpretation

    def rank_opportunities(
        self, interpretation: AnalysisInterpretation
    ) -> list[RefactoringOpportunity]:
        """Return opportunities sorted by priority (highest first).

        Opportunities are already ranked by the LLM, but this ensures consistent ordering.
        """
        return sorted(interpretation.opportunities, key=lambda o: o.priority, reverse=True)

    async def generate_report(self, interpretation: AnalysisInterpretation) -> str:
        """Generate human-readable markdown report.

        Args:
            interpretation: The structured interpretation to format.

        Returns:
            Markdown-formatted report string.
        """
        self.logger.info("Generating analysis report")

        # Serialize interpretation for prompt
        interpretation_json = interpretation.model_dump_json(indent=2)

        # Use low thinking level for formatting task
        report = self.llm.generate(
            prompt=REPORT_PROMPT.format(interpretation_json=interpretation_json),
            thinking_level="low",
        )

        return report.strip()

    def save_to_knowledge_graph(self, interpretation: AnalysisInterpretation) -> None:
        """Store learnings and decisions in knowledge graph.

        Args:
            interpretation: The interpretation to persist.
        """
        self.logger.info("Saving interpretation to knowledge graph")

        # Record the analysis decision
        decision = Decision(
            agent="analyzer",
            action_type="interpret_analysis",
            description=interpretation.summary,
            rationale="; ".join(interpretation.recommendations[:3]),
            affected_entities=[
                opp.entity_id for opp in interpretation.opportunities[:10]
            ],
            outcome="success",
        )
        self.kg.add_decision(decision)

        # Store key findings as learnings
        for finding in interpretation.key_findings:
            learning = Learning(
                category="analysis",
                content=finding,
                source="analyzer_agent",
                confidence=0.9,
            )
            self.kg.add_learning(learning)

        # Store architectural observations as learnings
        for observation in interpretation.architectural_observations:
            learning = Learning(
                category="architecture",
                content=observation,
                source="analyzer_agent",
                confidence=0.85,
            )
            self.kg.add_learning(learning)

        self.logger.info(
            f"Saved {len(interpretation.key_findings) + len(interpretation.architectural_observations)} learnings"
        )

    async def run(
        self, analysis_state: "AnalysisState", workspace_path: str | None = None
    ) -> tuple[AnalysisInterpretation, str]:
        """Run full analysis interpretation pipeline.

        Args:
            analysis_state: Completed analysis state.
            workspace_path: If provided, saves report to workspace/analysis_report.md.

        Returns:
            Tuple of (interpretation, report_markdown).
        """
        # Interpret analysis
        interpretation = await self.interpret_analysis(analysis_state)

        # Generate report
        report = await self.generate_report(interpretation)

        # Save to knowledge graph
        self.save_to_knowledge_graph(interpretation)

        # Optionally save report to file
        if workspace_path:
            report_path = Path(workspace_path) / "analysis_report.md"
            report_path.write_text(report, encoding="utf-8")
            self.logger.info(f"Saved analysis report to {report_path}")

        return interpretation, report
