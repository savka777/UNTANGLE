"""Marathon loop — the outer autonomous orchestrator for UNTANGLE.

Runs analyze → plan → refactor cycles until quality thresholds are met
or budget is exhausted. Designed for multi-hour/multi-day unattended runs.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.analyzer.smell_detector import SmellDetector
from src.checkpoint.budget import BudgetTracker
from src.checkpoint.manager import CheckpointManager
from src.graphs.analysis_graph import run_analysis
from src.graphs.planning_graph import run_planning
from src.graphs.refactoring_graph import run_refactoring
from src.knowledge.graph import KnowledgeGraph
from src.llm.client import BudgetExhaustedError
from src.logging.logger import Logger

logger = Logger(name="marathon")

DEFAULT_QUALITY_THRESHOLDS = {
    "max_god_class_methods": 30,
    "max_method_lines": 50,
    "no_circular_deps": True,
    "smell_reduction_pct": 50,  # Must reduce smells by this % from initial
}

MAX_CYCLES = 10
BUDGET_RESERVE_PCT = 10  # Stop if under 10% budget remaining


def _evaluate_quality(repo_path: str) -> dict[str, Any]:
    """Run smell detection and return quality scores."""
    detector = SmellDetector()
    try:
        report = detector.analyze_directory(repo_path)
        smells = report.smells

        god_classes = [s for s in smells if s.smell_type.value == "god_class"]
        long_methods = [s for s in smells if s.smell_type.value == "long_method"]

        return {
            "total_smells": len(smells),
            "god_classes": len(god_classes),
            "long_methods": len(long_methods),
            "smell_types": {s.smell_type.value: 0 for s in smells},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as e:
        logger.warning(f"Quality evaluation failed: {e}")
        return {"total_smells": -1, "error": str(e)}


def _check_thresholds(
    quality: dict[str, Any],
    initial_quality: dict[str, Any],
    thresholds: dict[str, Any],
) -> bool:
    """Check if quality thresholds are met. Returns True if all met."""
    if quality.get("total_smells", -1) < 0:
        return False  # Evaluation failed

    # God classes check
    if quality.get("god_classes", 0) > 0:
        return False

    # Long methods check
    if quality.get("long_methods", 0) > 0:
        return False

    # Smell reduction check
    initial_smells = initial_quality.get("total_smells", 1)
    current_smells = quality.get("total_smells", 0)
    if initial_smells > 0:
        reduction_pct = ((initial_smells - current_smells) / initial_smells) * 100
        target = thresholds.get("smell_reduction_pct", 50)
        if reduction_pct < target:
            return False

    return True


def _save_marathon_state(
    repo_path: str,
    state: dict[str, Any],
) -> None:
    """Persist marathon state to a JSON file alongside the knowledge graph."""
    path = Path(repo_path) / "marathon_state.json"
    with open(path, "w") as f:
        json.dump(state, f, indent=2, default=str)


def _load_marathon_state(repo_path: str) -> dict[str, Any] | None:
    """Load marathon state from disk if it exists."""
    path = Path(repo_path) / "marathon_state.json"
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return None


def run_marathon(
    workspace_path: str,
    workspace_id: str,
    autonomous: bool = True,
    max_cycles: int = MAX_CYCLES,
    quality_thresholds: dict[str, Any] | None = None,
    budget_tracker: BudgetTracker | None = None,
    use_sandbox: bool = True,
) -> dict[str, Any]:
    """Run the full marathon pipeline: analyze → plan → refactor → repeat.

    Args:
        workspace_path: Path to the repository workspace
        workspace_id: Workspace identifier
        autonomous: If True, auto-approve plans; if False, requires human approval
        max_cycles: Maximum number of analyze→plan→refactor cycles
        quality_thresholds: Target quality thresholds (uses defaults if None)
        budget_tracker: Budget tracker instance (creates new one if None)
        use_sandbox: If True, run tests/builds in Docker sandbox (default: True)

    Returns:
        Marathon results dict with cycle history, quality scores, and status
    """
    thresholds = quality_thresholds or DEFAULT_QUALITY_THRESHOLDS
    budget = budget_tracker or BudgetTracker()
    checkpoint_mgr = CheckpointManager()

    # Initialize session debug log for full narrative logging
    logger.init_session_log(workspace_path)

    # Check for existing marathon state (resume support)
    existing_state = _load_marathon_state(workspace_path)
    cycle_start = 0
    quality_scores: list[dict] = []
    initial_quality: dict[str, Any] = {}
    start_time: datetime | None = None

    if existing_state:
        cycle_start = existing_state.get("cycle_count", 0)
        quality_scores = existing_state.get("quality_scores", [])
        initial_quality = existing_state.get("initial_quality", {})
        # Restore start_time from previous run
        saved_start_time = existing_state.get("start_time")
        if saved_start_time:
            try:
                start_time = datetime.fromisoformat(saved_start_time)
            except (ValueError, TypeError):
                start_time = datetime.now(timezone.utc)
        else:
            start_time = datetime.now(timezone.utc)
        logger.log_narrative(f"Resuming marathon from cycle {cycle_start}", level="info")
    else:
        start_time = datetime.now(timezone.utc)
        logger.log_narrative("Starting new marathon run", level="info")
        logger.log_narrative(f"Target: reduce smells by {thresholds.get('smell_reduction_pct', 50)}%")

    # Pass start_time to web observatory if it's running
    try:
        from src.api.server import set_start_time
        set_start_time(start_time)
    except ImportError:
        pass

    status = "running"
    final_cycle = cycle_start

    for cycle in range(cycle_start, max_cycles):
        final_cycle = cycle
        logger.log_phase_change(f"cycle-{cycle}", f"cycle-{cycle + 1}")
        logger.log_narrative(f"=== MARATHON CYCLE {cycle + 1}/{max_cycles} ===", level="info")

        # Publish cycle update for dashboard
        try:
            from src.cli.events import DashboardEvent, EventBus, EventType
            bus = EventBus()
            if bus.has_subscribers:
                bus.publish(DashboardEvent(
                    type=EventType.CYCLE_UPDATE,
                    data={"cycle": cycle + 1, "max_cycles": max_cycles, "plan_steps": []},
                ))
        except Exception:
            pass

        # Budget gate
        if budget.cost_usage_pct >= (100 - BUDGET_RESERVE_PCT):
            logger.log_narrative(
                f"Budget reserve threshold reached ({budget.cost_usage_pct:.1f}% used). Stopping marathon.",
                level="warning"
            )
            status = "budget_exhausted"
            break

        # --- Step 1: Analysis (or re-analysis) ---
        try:
            logger.log_narrative("Running codebase analysis...")
            analysis_result = run_analysis(
                repo_path=workspace_path,
                workspace_id=workspace_id,
            )
        except Exception as e:
            logger.log_narrative(f"Analysis failed: {e}", level="error")
            status = "completed"
            break

        # Evaluate initial quality on first cycle
        if not initial_quality:
            initial_quality = _evaluate_quality(workspace_path)
            logger.log_narrative(
                f"Initial quality baseline: {initial_quality.get('total_smells', 0)} smells "
                f"({initial_quality.get('god_classes', 0)} god classes, "
                f"{initial_quality.get('long_methods', 0)} long methods)",
                level="info"
            )

        # Check if there are refactoring opportunities
        opportunities = analysis_result.get("refactoring_opportunities", [])
        if not opportunities:
            logger.log_narrative("No more refactoring opportunities found. Marathon complete!", level="success")
            status = "completed"
            break

        logger.log_narrative(f"Found {len(opportunities)} refactoring opportunities")

        # --- Step 2: Planning ---
        try:
            logger.log_narrative("Generating refactoring plan...")
            plan_result = run_planning(
                repo_path=workspace_path,
                workspace_id=workspace_id,
            )
        except BudgetExhaustedError:
            logger.log_narrative("Budget exhausted during planning", level="warning")
            status = "budget_exhausted"
            break
        except Exception as e:
            logger.log_narrative(f"Planning failed: {e}", level="error")
            break

        plan_steps = plan_result.get("proposed_plan", [])
        if not plan_steps:
            logger.log_narrative("No plan steps generated. Marathon complete.", level="success")
            status = "completed"
            break

        logger.log_narrative(f"Plan generated with {len(plan_steps)} steps", level="success")

        # In autonomous mode, auto-approve. In manual mode, the CLI handles approval.
        if not autonomous:
            logger.log_narrative("Plan generated. Awaiting manual approval.", level="info")
            status = "paused"
            _save_marathon_state(workspace_path, {
                "cycle_count": cycle,
                "quality_scores": quality_scores,
                "initial_quality": initial_quality,
                "status": status,
                "pending_plan": plan_steps,
                "start_time": start_time.isoformat() if start_time else None,
            })
            break

        # Save plan to knowledge graph
        kg_path = Path(workspace_path) / "knowledge_graph.json"
        try:
            kg = KnowledgeGraph(storage_path=str(kg_path))
            from src.knowledge.models import RefactoringPlan, RefactoringStep
            plan_obj = RefactoringPlan(
                goal=plan_result.get("plan_rationale", "Autonomous refactoring cycle"),
                summary=f"Cycle {cycle + 1} plan with {len(plan_steps)} steps",
                steps=[
                    RefactoringStep(
                        order=s.get("order", i),
                        action=s.get("action", "unknown"),
                        target=s.get("target", ""),
                        description=s.get("description", ""),
                        estimated_risk=s.get("risk", "medium"),
                        dependencies=[str(d) for d in s.get("dependencies", [])],
                    )
                    for i, s in enumerate(plan_steps)
                ],
                status="approved",
                approved_at=datetime.now(timezone.utc),
            )
            kg.add_plan(plan_obj)
        except Exception as e:
            logger.warning(f"Could not save plan to knowledge graph: {e}")

        # Publish plan steps for dashboard
        try:
            from src.cli.events import DashboardEvent, EventBus, EventType
            bus = EventBus()
            if bus.has_subscribers:
                bus.publish(DashboardEvent(
                    type=EventType.CYCLE_UPDATE,
                    data={"cycle": cycle + 1, "max_cycles": max_cycles, "plan_steps": plan_steps},
                ))
        except Exception:
            pass

        # --- Step 3: Refactoring execution ---
        try:
            logger.log_narrative(f"Executing refactoring plan ({len(plan_steps)} steps)...")
            with checkpoint_mgr.saver() as saver:
                exec_result = run_refactoring(
                    repo_path=workspace_path,
                    workspace_id=f"{workspace_id}-cycle-{cycle}",
                    plan_steps=plan_steps,
                    checkpointer=saver,
                    use_sandbox=use_sandbox,
                )
        except BudgetExhaustedError:
            logger.log_narrative("Budget exhausted during refactoring", level="warning")
            status = "budget_exhausted"
            break
        except Exception as e:
            logger.log_narrative(f"Refactoring failed: {e}", level="error")
            break

        completed = len(exec_result.get("completed_changes", []))
        failed = len(exec_result.get("failed_changes", []))
        logger.log_narrative(
            f"Cycle {cycle + 1} execution complete: {completed} steps succeeded, {failed} failed",
            level="success" if failed == 0 else "warning"
        )

        # --- Step 4: Quality evaluation ---
        logger.log_narrative("Evaluating code quality...")
        quality = _evaluate_quality(workspace_path)
        quality_scores.append(quality)

        # Calculate and log quality improvement
        initial_smells = initial_quality.get("total_smells", 0)
        current_smells = quality.get("total_smells", 0)
        if initial_smells > 0:
            reduction_pct = ((initial_smells - current_smells) / initial_smells) * 100
            logger.log_narrative(
                f"Quality: {current_smells} smells (was {initial_smells}, {reduction_pct:.1f}% reduction)",
                level="success" if reduction_pct > 0 else "warning"
            )

        # Log to session debug log
        from src.logging.logger import _session_log
        if _session_log:
            _session_log.log_cycle_summary(
                cycle=cycle + 1,
                completed=completed,
                failed=failed,
                quality_score=current_smells,
                initial_score=initial_smells,
            )

        # Save marathon state for resume
        _save_marathon_state(workspace_path, {
            "cycle_count": cycle + 1,
            "quality_scores": quality_scores,
            "initial_quality": initial_quality,
            "status": "running",
            "start_time": start_time.isoformat() if start_time else None,
        })

        # --- Step 5: Check thresholds ---
        if _check_thresholds(quality, initial_quality, thresholds):
            logger.log_narrative("Quality thresholds met! Marathon complete.", level="success")
            status = "completed"
            break

        logger.log_narrative(
            f"Quality threshold not yet met. Continuing to cycle {cycle + 2}...",
            level="info"
        )

    # Final state
    final_state = {
        "status": status,
        "cycle_count": final_cycle + 1,
        "max_cycles": max_cycles,
        "quality_scores": quality_scores,
        "initial_quality": initial_quality,
        "budget_used_pct": budget.cost_usage_pct,
        "total_cost": budget.total_cost_usd,
        "total_tokens": budget.total_tokens,
        "start_time": start_time.isoformat() if start_time else None,
    }

    _save_marathon_state(workspace_path, final_state)

    # Final narrative summary
    logger.log_narrative(f"=== MARATHON COMPLETE ===", level="success")
    logger.log_narrative(f"Status: {status}")
    logger.log_narrative(f"Cycles completed: {final_cycle + 1}/{max_cycles}")
    logger.log_narrative(f"Budget used: ${budget.total_cost_usd:.4f} ({budget.cost_usage_pct:.1f}%)")
    logger.log_narrative(f"Total tokens: {budget.total_tokens:,}")

    if quality_scores:
        final_quality = quality_scores[-1]
        initial_smells = initial_quality.get("total_smells", 0)
        final_smells = final_quality.get("total_smells", 0)
        if initial_smells > 0:
            reduction = ((initial_smells - final_smells) / initial_smells) * 100
            logger.log_narrative(
                f"Smell reduction: {initial_smells} -> {final_smells} ({reduction:.1f}%)",
                level="success" if reduction > 0 else "warning"
            )

    budget.print_summary()

    return final_state
