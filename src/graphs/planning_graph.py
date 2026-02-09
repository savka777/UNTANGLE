"""LangGraph workflow for refactoring plan generation."""

import json
from pathlib import Path
from typing import Any

from langgraph.graph import END, StateGraph

from src.checkpoint.budget import BudgetTracker
from src.graphs.state import PlanningState
from src.knowledge.graph import KnowledgeGraph
from src.llm.client import LLMClient
from src.logging.logger import Logger

# Module-level logger for narrative logging
logger = Logger(name="planner")

# --- Node Functions ---

_PLAN_SYSTEM_INSTRUCTION = """\
You are a senior software architect specializing in legacy code refactoring.
You analyze codebases and produce structured, actionable refactoring plans.
You prioritize safety (tests first), incremental changes, and clear rationale.
"""

_PLAN_PROMPT_TEMPLATE = """\
Based on the following analysis of a legacy Java codebase, generate a structured
refactoring plan.

## Analysis Summary
{analysis_summary}

## Refactoring Opportunities
{opportunities_json}

{feedback_section}

Generate a JSON refactoring plan with this structure:
{{
  "goal": "High-level goal of this refactoring cycle",
  "summary": "Brief summary of the plan",
  "steps": [
    {{
      "order": 1,
      "action": "extract_module|split_class|add_tests|rename|inline|extract_method|...",
      "target": "path/to/File.java or ClassName",
      "description": "What to do and why",
      "risk": "low|medium|high",
      "dependencies": [],
      "effort": "small|medium|large"
    }}
  ],
  "rationale": "Why this ordering and these targets"
}}

Rules:
- Order steps so dependencies come first (e.g., extract before rename)
- Include test-writing steps for code that lacks coverage
- Keep each step atomic — one logical change per step
- Prefer low-risk changes first to build momentum
- Maximum 15 steps per plan (focus on highest-impact items)
"""


def load_analysis(state: PlanningState) -> dict[str, Any]:
    """Load analysis results from knowledge graph. No LLM call."""
    repo_path = state.get("repo_path", "")
    if not repo_path:
        logger.log_narrative("No repo_path provided for planning", level="error")
        return {"analysis_summary": "No repo_path provided.", "refactoring_opportunities": []}

    kg_path = Path(repo_path) / "knowledge_graph.json"
    if not kg_path.exists():
        logger.log_narrative("No knowledge graph found - run analysis first", level="warning")
        return {"analysis_summary": "No knowledge graph found. Run analysis first.", "refactoring_opportunities": []}

    logger.log_narrative("Loading analysis from knowledge graph...")

    kg = KnowledgeGraph(storage_path=str(kg_path))
    summary = kg.summary()

    # Build analysis summary from entities
    entities_with_smells = kg.get_entities_with_smells()
    smelly_names = [f"{e.name} ({e.entity_type}): {', '.join(e.smells)}" for e in entities_with_smells[:20]]

    analysis_text = (
        f"Total entities: {summary['total_entities']}\n"
        f"Entities with smells: {summary['entities_with_smells']}\n"
        f"Entity types: {summary['entity_types']}\n\n"
        f"Top problematic entities:\n" + "\n".join(f"- {s}" for s in smelly_names)
    )

    # Build opportunities list, filtering out already-completed refactorings
    opportunities = []
    for entity in entities_with_smells:
        if entity.refactoring_status in ("completed", "in_progress"):
            continue
        opportunities.append({
            "entity_name": entity.name,
            "entity_type": entity.entity_type,
            "path": entity.path,
            "smells": entity.smells,
            "line_count": entity.line_count,
            "method_count": entity.method_count,
        })

    # Use existing analysis_summary from state if available (from analysis workflow)
    existing_summary = state.get("analysis_summary", "")
    if existing_summary:
        analysis_text = existing_summary + "\n\n" + analysis_text

    logger.log_narrative(
        f"Found {len(opportunities)} refactoring opportunities "
        f"({summary['entities_with_smells']} entities with smells)",
        level="success"
    )

    return {
        "analysis_summary": analysis_text,
        "refactoring_opportunities": opportunities,
    }


def generate_plan(state: PlanningState) -> dict[str, Any]:
    """Call LLM to generate a structured refactoring plan."""
    analysis_summary = state.get("analysis_summary", "")
    opportunities = state.get("refactoring_opportunities", [])
    feedback = state.get("plan_feedback", "")

    if not opportunities:
        logger.log_narrative("No refactoring opportunities to plan", level="warning")
        return {
            "proposed_plan": [],
            "plan_rationale": "No refactoring opportunities found.",
            "estimated_effort": {},
            "risk_assessment": {},
        }

    logger.log_narrative(f"Generating refactoring plan from {len(opportunities)} opportunities...")

    feedback_section = ""
    if feedback:
        logger.log_narrative(f"Incorporating feedback from previous plan: {feedback[:100]}...")
        feedback_section = f"## Previous Feedback\nThe user provided this feedback on the last plan:\n{feedback}\nPlease revise the plan accordingly.\n"

    prompt = _PLAN_PROMPT_TEMPLATE.format(
        analysis_summary=analysis_summary,
        opportunities_json=json.dumps(opportunities[:15], indent=2),
        feedback_section=feedback_section,
    )

    budget = BudgetTracker()
    plan_logger = Logger(name="planner")
    llm = LLMClient(budget_tracker=budget, logger=plan_logger, agent_name="planner")

    plan_data = llm.generate_json(
        prompt=prompt,
        system_instruction=_PLAN_SYSTEM_INSTRUCTION,
        thinking_level="high",
    )

    # Extract structured fields
    steps = plan_data.get("steps", [])
    rationale = plan_data.get("rationale", "")

    # Build effort and risk maps
    effort_map = {}
    risk_map = {}
    plan_steps = []
    for step in steps:
        step_id = f"step_{step.get('order', 0)}"
        effort_map[step_id] = step.get("effort", "medium")
        risk_map[step_id] = step.get("risk", "medium")
        plan_steps.append({
            "order": step.get("order", 0),
            "action": step.get("action", "unknown"),
            "target": step.get("target", ""),
            "description": step.get("description", ""),
            "risk": step.get("risk", "medium"),
            "dependencies": step.get("dependencies", []),
            "status": "pending",
        })

    # Narrative logging of the generated plan
    logger.log_narrative(f"Generated plan with {len(plan_steps)} steps", level="success")
    for i, step in enumerate(plan_steps[:5], 1):  # Log first 5 steps
        logger.log_narrative(
            f"  Step {step['order']}: {step['action']} -> {step['target'][:50]}",
            level="info"
        )
    if len(plan_steps) > 5:
        logger.log_narrative(f"  ... and {len(plan_steps) - 5} more steps")
    if rationale:
        logger.log_narrative(f"Rationale: {rationale[:200]}...")

    return {
        "proposed_plan": plan_steps,
        "plan_rationale": rationale,
        "estimated_effort": effort_map,
        "risk_assessment": risk_map,
        "tokens_used": budget.total_tokens,
        "cost_usd": budget.total_cost_usd,
    }


def present_plan(state: PlanningState) -> dict[str, Any]:
    """Format plan for display and set approval to False (awaiting human)."""
    return {"plan_approved": False}


# --- Graph Builder ---


def build_planning_graph() -> StateGraph:
    """Build the planning workflow graph."""
    graph = StateGraph(PlanningState)

    graph.add_node("load_analysis", load_analysis)
    graph.add_node("generate_plan", generate_plan)
    graph.add_node("present_plan", present_plan)

    graph.set_entry_point("load_analysis")
    graph.add_edge("load_analysis", "generate_plan")
    graph.add_edge("generate_plan", "present_plan")
    graph.add_edge("present_plan", END)

    return graph


def create_planning_workflow():
    """Create a compiled planning workflow."""
    graph = build_planning_graph()
    return graph.compile()


# --- Runner ---


def run_planning(
    repo_path: str,
    workspace_id: str,
    feedback: str = "",
) -> PlanningState:
    """Run the planning workflow.

    Args:
        repo_path: Path to the repository workspace
        workspace_id: Workspace identifier
        feedback: Optional feedback from previous plan rejection

    Returns:
        Final planning state with proposed plan
    """
    workflow = create_planning_workflow()

    initial_state: PlanningState = {
        "workspace_id": workspace_id,
        "repo_path": repo_path,
        "analysis_summary": "",
        "refactoring_opportunities": [],
        "proposed_plan": [],
        "plan_rationale": "",
        "estimated_effort": {},
        "risk_assessment": {},
        "plan_approved": False,
        "plan_feedback": feedback,
        "tokens_used": 0,
        "cost_usd": 0.0,
    }

    return workflow.invoke(initial_state)
