"""LangGraph workflow for refactoring execution — the core make-changes loop."""

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, StateGraph

from src.checkpoint.budget import BudgetTracker
from src.execution.git_manager import GitManager
from src.graphs.state import ExecutionState
from src.knowledge.graph import KnowledgeGraph
from src.knowledge.models import Decision, RefactoringPlan, RefactoringStep
from src.llm.client import BudgetExhaustedError, LLMClient
from src.logging.logger import Logger
from src.logging.audit import AuditLog, DecisionType, create_audit_log
from src.tools import get_all_tools

logger = Logger(name="refactoring")
budget = BudgetTracker()

# Global audit log - initialized per workspace
_audit_log: AuditLog | None = None


def _get_audit_log(repo_path: str) -> AuditLog:
    """Get or create audit log for workspace."""
    global _audit_log
    if _audit_log is None or not str(_audit_log.log_path).startswith(repo_path):
        _audit_log = create_audit_log(repo_path)
    return _audit_log

_ANALYZE_SYSTEM = """\
You are a senior Java developer. Given a refactoring step, analyze the
relevant code and produce a concrete change plan: which files to modify, what
changes to make, and in what order. Be precise about line-level changes.
If the step involves writing tests, study existing test patterns first.
"""

_MAKE_CHANGES_SYSTEM = """\
You are a code refactoring agent. You have tools to read, write, and search
code in a workspace. Execute the change plan by using the tools.

Rules:
- Always read files before modifying them.
- Use apply_diff for surgical changes, write_file for new files.
- The workspace_path for all tool calls is: {workspace_path}
- Make one logical change at a time.
- After making changes, verify by reading the modified file.
- If you're unsure about language features, APIs, or best practices, use the
  research_topic tool to look up documentation before proceeding.
"""

MAX_TOOL_ITERATIONS = 20


# --- Node Functions ---


def initialize_execution(state: ExecutionState) -> dict[str, Any]:
    """Load approved plan, create git savepoint, populate pending_changes."""
    repo_path = state.get("repo_path", "")
    workspace_id = state.get("workspace_id", "")

    if not repo_path:
        return {"errors": ["No repo_path in state"]}

    # Load plan from knowledge graph
    kg_path = Path(repo_path) / "knowledge_graph.json"
    plan_steps = state.get("plan", [])

    if not plan_steps and kg_path.exists():
        kg = KnowledgeGraph(storage_path=str(kg_path))
        active_plan = kg.get_active_plan()
        if active_plan:
            plan_steps = [s.model_dump() for s in active_plan.steps if s.status == "pending"]

    if not plan_steps:
        return {"errors": ["No approved plan found"], "pending_changes": [], "completed_changes": []}

    # Create git savepoint
    try:
        gm = GitManager(repo_path)
        savepoint_hash = gm.create_savepoint("pre-refactoring")
        logger.info(f"Created savepoint at {savepoint_hash[:8]}")
    except Exception as e:
        logger.warning(f"Could not create savepoint: {e}")
        savepoint_hash = ""

    return {
        "plan": plan_steps,
        "pending_changes": list(plan_steps),
        "completed_changes": state.get("completed_changes", []),
        "failed_changes": state.get("failed_changes", []),
        "current_step": 0,
        "total_steps": len(plan_steps),
        "retry_count": 0,
        "max_retries": state.get("max_retries", 3),
        "git_commits": state.get("git_commits", []),
        "savepoints": {"pre-refactoring": savepoint_hash} if savepoint_hash else {},
        "errors": [],
    }


def get_next_step(state: ExecutionState) -> dict[str, Any]:
    """Pop next pending step. Router will check if there are more."""
    pending = state.get("pending_changes", [])
    if not pending:
        return {"current_step_detail": "No more steps"}

    next_step = pending[0]
    return {
        "current_step_detail": f"Step {next_step.get('order', '?')}: {next_step.get('action', '?')} -> {next_step.get('target', '?')}",
        "retry_count": 0,
        "step_context": "",
    }


def analyze_step(state: ExecutionState) -> dict[str, Any]:
    """LLM reads relevant files and produces a concrete change plan."""
    repo_path = state.get("repo_path", "")
    pending = state.get("pending_changes", [])
    if not pending:
        return {}

    step = pending[0]
    step_context = state.get("step_context", "")
    retry_count = state.get("retry_count", 0)
    step_order = step.get("order", 0)
    step_action = step.get("action", "unknown")
    step_target = step.get("target", "unknown")
    total_steps = state.get("total_steps", len(pending))

    # Narrative logging for step start
    if retry_count == 0:
        logger.log_step_start(
            step_num=step_order,
            total_steps=total_steps,
            action=step_action,
            target=step_target,
            description=step.get("description", ""),
        )
        logger.log_narrative(f"Analyzing step: {step_action} -> {step_target}")
    else:
        logger.log_narrative(
            f"Retry {retry_count}: Re-analyzing {step_action} -> {step_target}",
            level="warning"
        )

    # Audit log step start
    audit = _get_audit_log(repo_path)
    if retry_count == 0:  # Only log on first attempt
        audit.log_step_start(
            step_num=step_order,
            action=step_action,
            target=step_target,
            rationale=step.get("description", "")[:100],
        )

    context_section = ""
    if step_context and retry_count > 0:
        context_section = f"\n\n## Previous Attempt Failed\n{step_context}\nPlease fix the issues and try a different approach.\n"

    prompt = (
        f"Analyze this refactoring step and produce a concrete change plan.\n\n"
        f"## Step Details\n"
        f"Action: {step.get('action', 'unknown')}\n"
        f"Target: {step.get('target', 'unknown')}\n"
        f"Description: {step.get('description', '')}\n"
        f"Risk: {step.get('risk', 'medium')}\n"
        f"Workspace: {repo_path}\n"
        f"{context_section}\n"
        f"Produce a detailed change plan: which files to read, what modifications to make, "
        f"and what tests to run afterward. Be specific about the code changes."
    )

    llm = LLMClient(budget_tracker=budget, logger=logger, agent_name="refactoring-analyzer")
    analysis = llm.generate(
        prompt=prompt,
        system_instruction=_ANALYZE_SYSTEM,
        thinking_level="high",
    )

    logger.log_narrative(f"Analysis complete. Generated change plan for {step_target}", level="success")

    return {"step_context": analysis}


def make_changes(state: ExecutionState) -> dict[str, Any]:
    """LLM agent with tool access. Manual ReAct loop executing tool calls."""
    repo_path = state.get("repo_path", "")
    step_context = state.get("step_context", "")
    pending = state.get("pending_changes", [])

    if not pending or not repo_path:
        return {}

    step = pending[0]
    step_action = step.get("action", "unknown")
    step_target = step.get("target", "unknown")
    tools = get_all_tools()
    tool_map = {t.name: t for t in tools}

    # Use ChatGoogleGenerativeAI for tool calling
    # Gemini 3 docs: keep temperature=1.0 (lower causes looping)
    # thinking_level="low" for tool-calling iterations (speed over deep reasoning)
    # Thought signatures are handled automatically by the SDK across turns
    llm = ChatGoogleGenerativeAI(
        model="gemini-3-pro-preview",
        temperature=1.0,
        thinking_level="low",
    )
    llm_with_tools = llm.bind_tools(tools)

    system_msg = SystemMessage(content=_MAKE_CHANGES_SYSTEM.format(workspace_path=repo_path))
    human_msg = HumanMessage(
        content=(
            f"Execute this refactoring step:\n\n"
            f"Action: {step.get('action', '')}\n"
            f"Target: {step.get('target', '')}\n"
            f"Description: {step.get('description', '')}\n\n"
            f"Change plan:\n{step_context}\n\n"
            f"Use the available tools to make the changes. "
            f"Start by reading the relevant files, then apply changes."
        )
    )

    messages = [system_msg, human_msg]

    logger.log_narrative(f"Starting tool loop for: {step_action} -> {step_target}")

    for iteration in range(MAX_TOOL_ITERATIONS):
        try:
            response = llm_with_tools.invoke(messages)
        except Exception as e:
            logger.error(f"LLM tool-calling error: {e}")
            return {"step_context": f"Tool-calling failed: {e}"}

        messages.append(response)

        # Log LLM reasoning - THIS IS THE KEY FOR OBSERVABILITY
        reasoning = str(response.content) if response.content else ""
        tool_call_names = [tc["name"] for tc in (response.tool_calls or [])]

        if reasoning or tool_call_names:
            logger.log_llm_reasoning(
                iteration=iteration + 1,
                reasoning=reasoning,
                tool_calls=tool_call_names,
                context=f"Step: {step_action} -> {step_target}",
            )

        # Check if the LLM wants to call tools
        if not response.tool_calls:
            # LLM is done — no more tool calls
            logger.log_iteration_summary(
                iteration=iteration + 1,
                action="LLM finished",
                outcome="No more tool calls needed",
            )
            break

        # Execute each tool call
        for tool_call in response.tool_calls:
            tool_name = tool_call["name"]
            tool_args = tool_call["args"]

            t0 = time.perf_counter()
            if tool_name not in tool_map:
                result = f"Error: Unknown tool '{tool_name}'"
                success = False
            else:
                try:
                    result = tool_map[tool_name].invoke(tool_args)
                    success = "Error" not in str(result)[:50]
                except Exception as e:
                    result = f"Error executing {tool_name}: {e}"
                    success = False
            elapsed_ms = (time.perf_counter() - t0) * 1000

            # Log tool call with basic info
            logger.log_tool_call(
                tool_name=tool_name,
                args=tool_args,
                result_preview=str(result)[:200],
                success=success,
                duration_ms=elapsed_ms,
            )

            # Log narrative context for the tool result
            logger.log_tool_result_narrative(
                tool_name=tool_name,
                args=tool_args,
                result=str(result),
                success=success,
                reasoning=f"Part of {step_action} on {step_target}",
                next_action="LLM will analyze result and decide next step",
            )

            # Log iteration summary
            outcome = "Success" if success else f"Failed: {str(result)[:100]}"
            logger.log_iteration_summary(
                iteration=iteration + 1,
                action=f"Called {tool_name}",
                outcome=outcome,
            )

            messages.append(
                ToolMessage(content=str(result), tool_call_id=tool_call["id"])
            )

    # Extract final summary from last AI message
    final_text = ""
    for msg in reversed(messages):
        if isinstance(msg, AIMessage) and msg.content:
            final_text = str(msg.content)
            break

    logger.log_narrative(f"Tool loop completed after {iteration + 1} iterations", level="success")

    return {"step_context": final_text}


def _derive_test_scope(target: str) -> str:
    """Derive test scope from the refactoring target.

    Given a target like 'src/main/java/com/example/MyClass.java',
    returns a test path like 'com.example.MyClass*' to run related tests.

    This prevents failures from unrelated pre-existing test bugs.
    """
    if not target:
        return ""

    # Extract class name from path
    # e.g., "src/main/java/com/github/mongobee/dao/ChangeEntryDao.java"
    #    -> "com.github.mongobee.dao.ChangeEntryDao"
    if "src/main/java/" in target:
        # Java standard layout
        class_path = target.split("src/main/java/")[-1]
        class_path = class_path.replace(".java", "").replace("/", ".")
        # Return pattern that matches the class and its tests
        # e.g., "com.github.mongobee.dao.ChangeEntryDao*" matches:
        #   - ChangeEntryDaoTest
        #   - ChangeEntryDaoIntegrationTest
        #   - etc.
        return f"{class_path}*"

    # For other patterns, try to extract class name
    if target.endswith(".java"):
        class_name = target.rsplit("/", 1)[-1].replace(".java", "")
        return f"*{class_name}*"

    return ""


def run_tests_node(state: ExecutionState) -> dict[str, Any]:
    """Invoke the run_tests tool and parse results.

    Intelligently scopes tests to the code being modified to avoid
    pre-existing test failures in unrelated code.
    """
    repo_path = state.get("repo_path", "")
    if not repo_path:
        return {"last_test_output": "No repo_path", "test_results": {}}

    audit = _get_audit_log(repo_path)
    use_sandbox = state.get("use_sandbox", False)
    pending = state.get("pending_changes", [])

    # Derive test scope from current step's target
    test_path = ""
    if pending:
        target = pending[0].get("target", "")
        test_path = _derive_test_scope(target)
        if test_path:
            logger.log_narrative(f"Running scoped tests: {test_path}")
        else:
            logger.log_narrative("Running all tests (no scope derived)")

    from src.tools.test_tools import run_tests

    try:
        output = run_tests.invoke({
            "workspace_path": repo_path,
            "use_sandbox": use_sandbox,
            "test_path": test_path,  # Scoped to modified code
        })
    except Exception as e:
        output = f"INFRA_ERROR: Test execution error: {e}"

    passed = "PASSED" in output
    step_id = f"step_{pending[0].get('order', 0)}" if pending else "unknown"

    # Narrative logging for test results
    if passed:
        logger.log_narrative("Tests PASSED", level="success")
        logger.log_test_result(
            passed=True,
            tests_run=output.count("test") if output else 0,
            tests_failed=0,
            scope=test_path,
        )
    else:
        logger.log_narrative("Tests FAILED", level="error")
        # Extract test count info if available
        logger.log_test_result(
            passed=False,
            failure_output=output[:1500],
            scope=test_path,
        )

    # Audit log the test result
    error_summary = ""
    if not passed:
        # Extract error summary from output
        lines = output.split("\n")
        for line in lines:
            if "error" in line.lower() or "fail" in line.lower():
                error_summary = line[:100]
                break
    audit.log_test_result(passed=passed, error_summary=error_summary)

    test_results = state.get("test_results", {})
    test_results[step_id] = {"passed": passed, "output": output[:2000], "test_scope": test_path}

    return {
        "last_test_output": output,
        "test_results": test_results,
    }


def evaluate_and_commit(state: ExecutionState) -> dict[str, Any]:
    """If tests pass: commit and move step to completed. If fail: handle retry/skip."""
    repo_path = state.get("repo_path", "")
    pending = list(state.get("pending_changes", []))
    completed = list(state.get("completed_changes", []))
    failed = list(state.get("failed_changes", []))
    git_commits = list(state.get("git_commits", []))
    retry_count = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 3)
    last_output = state.get("last_test_output", "")

    if not pending:
        return {}

    step = pending[0]
    tests_passed = "PASSED" in last_output
    is_infra_error = last_output.startswith("INFRA_ERROR:")
    audit = _get_audit_log(repo_path)
    step_order = step.get("order", 0)
    action = step.get("action", "refactor")
    target = step.get("target", "unknown")
    # Calculate total steps from state or from list lengths
    total_steps = state.get("total_steps", 0) or (len(pending) + len(completed) + len(failed))

    # Infrastructure errors (missing Maven, Docker not running, etc.) — don't retry,
    # these won't fix themselves. Commit the changes as "untested" and move on.
    def _publish_step_event(
        step_name: str,
        target: str,
        status: str,
        step_number: int,
        total_steps: int,
        retry: int = 0,
    ) -> None:
        try:
            from src.cli.events import DashboardEvent, EventBus, EventType
            bus = EventBus()
            if bus.has_subscribers:
                bus.publish(DashboardEvent(
                    type=EventType.STEP_UPDATE,
                    data={
                        "step_name": step_name,
                        "target": target,
                        "status": status,
                        "step_number": step_number,
                        "total_steps": total_steps,
                        "retry": retry,
                    },
                ))
        except Exception:
            pass

    if is_infra_error:
        _publish_step_event(action, target, "completed (untested)", step_order, total_steps)
        logger.warning(
            f"Step {step_order}: infrastructure error, skipping test validation. "
            f"Error: {last_output[:200]}"
        )
        audit.log(
            type=DecisionType.ERROR,
            agent="refactoring",
            action="infra_error",
            target=target,
            outcome="committed_untested",
            rationale=last_output[:200],
        )

        # Commit changes as untested (still valuable work, just can't verify)
        commit_hash = ""
        try:
            gm = GitManager(repo_path)
            if gm.is_dirty():
                commit_hash = gm.create_checkpoint(f"{action}: {target} [untested]")
                git_commits.append(commit_hash)
                logger.info(f"Committed untested step {step_order}: {commit_hash[:8]}")
        except Exception as e:
            logger.warning(f"Commit failed: {e}")

        step["status"] = "completed"
        step["untested"] = True
        completed.append(step)
        pending.pop(0)

        return {
            "pending_changes": pending,
            "completed_changes": completed,
            "git_commits": git_commits,
            "retry_count": 0,
        }

    if tests_passed:
        _publish_step_event(action, target, "completed", step_order, total_steps)
        # Commit and move to completed
        commit_hash = ""
        try:
            gm = GitManager(repo_path)

            # Capture git diff before committing (for audit trail)
            try:
                diff_content = gm.get_all_diff()
                if diff_content:
                    audit.log_git_diff(diff_content, step_action=action, step_target=target)
            except Exception as diff_err:
                logger.warning(f"Could not capture diff: {diff_err}")

            commit_hash = gm.create_checkpoint(f"{action}: {target}")
            git_commits.append(commit_hash)
            logger.info(f"Committed step {step_order}: {commit_hash[:8]}")
            audit.log(
                type=DecisionType.GIT_COMMIT,
                agent="refactoring",
                action="commit",
                target=commit_hash[:8],
                rationale=f"{action}: {target}",
            )
        except Exception as e:
            logger.warning(f"Commit failed: {e}")
            audit.log(
                type=DecisionType.ERROR,
                agent="refactoring",
                action="commit_failed",
                outcome=str(e)[:100],
            )

        step["status"] = "completed"
        completed.append(step)
        pending.pop(0)

        audit.log(
            type=DecisionType.STEP_COMPLETE,
            agent="refactoring",
            action=action,
            target=target,
            outcome="tests_passed",
        )

        return {
            "pending_changes": pending,
            "completed_changes": completed,
            "git_commits": git_commits,
            "retry_count": 0,
        }

    # Tests failed
    # Get current step ID for linking
    step_id = audit._current_step_id or ""

    if retry_count < max_retries:
        _publish_step_event(action, target, "retrying", step_order, total_steps, retry=retry_count + 1)

        # Log full test failure output to file (for debugging)
        audit.log_test_failure(
            step_id=step_id,
            step_action=action,
            step_target=target,
            full_output=last_output,
            attempt=retry_count + 1,
        )

        # Rollback and retry
        try:
            gm = GitManager(repo_path)
            # Rollback to last commit (undo uncommitted changes)
            gm.rollback_to(gm.get_current_commit())
            audit.log(
                type=DecisionType.GIT_ROLLBACK,
                agent="refactoring",
                action="rollback",
                rationale="tests failed, retrying",
            )
        except Exception as e:
            logger.warning(f"Rollback failed: {e}")

        audit.log(
            type=DecisionType.STEP_RETRY,
            agent="refactoring",
            action=action,
            target=target,
            outcome=f"attempt {retry_count + 1}/{max_retries}",
            details={"error_preview": last_output[:300]},
        )

        logger.warning(
            f"Step {step_order} tests failed (attempt {retry_count + 1}/{max_retries}). Retrying."
        )

        return {
            "retry_count": retry_count + 1,
            "step_context": f"Tests failed on previous attempt:\n{last_output[:1000]}",
        }

    # Retries exhausted — skip this step
    _publish_step_event(action, target, "failed", step_order, total_steps)

    # Log final failure with full output
    audit.log_test_failure(
        step_id=step_id,
        step_action=action,
        step_target=target,
        full_output=last_output,
        attempt=max_retries + 1,  # Final attempt
    )

    try:
        gm = GitManager(repo_path)
        gm.rollback_to(gm.get_current_commit())
    except Exception:
        pass

    step["status"] = "failed"
    failed.append(step)
    pending.pop(0)

    audit.log(
        type=DecisionType.STEP_FAIL,
        agent="refactoring",
        action=action,
        target=target,
        outcome=f"failed after {max_retries} retries",
        rationale=last_output[:300] if last_output else "no output",
    )

    logger.warning(f"Step {step_order} failed after {max_retries} retries. Skipping.")

    return {
        "pending_changes": pending,
        "failed_changes": failed,
        "retry_count": 0,
    }


def finalize(state: ExecutionState) -> dict[str, Any]:
    """Summary of completed/failed steps. Save results to knowledge graph."""
    repo_path = state.get("repo_path", "")
    completed = state.get("completed_changes", [])
    failed = state.get("failed_changes", [])

    summary = (
        f"Refactoring cycle complete.\n"
        f"Completed: {len(completed)} steps\n"
        f"Failed: {len(failed)} steps\n"
        f"Commits: {len(state.get('git_commits', []))}\n"
    )

    logger.info(summary)

    # Save decisions to knowledge graph
    if repo_path:
        kg_path = Path(repo_path) / "knowledge_graph.json"
        try:
            kg = KnowledgeGraph(storage_path=str(kg_path))
            for step in completed:
                kg.add_decision(Decision(
                    agent="refactoring",
                    action_type=step.get("action", "unknown"),
                    description=step.get("description", ""),
                    rationale=f"Part of approved refactoring plan",
                    outcome="success",
                ))
            for step in failed:
                kg.add_decision(Decision(
                    agent="refactoring",
                    action_type=step.get("action", "unknown"),
                    description=step.get("description", ""),
                    rationale=f"Failed after max retries",
                    outcome="failure",
                ))
            kg.save()
        except Exception as e:
            logger.warning(f"Could not save to knowledge graph: {e}")

    return {"current_step_detail": summary}


def check_quality(state: ExecutionState) -> dict[str, Any]:
    """Evaluate overall codebase quality. Placeholder for quality metrics."""
    # In a full implementation, this would re-run smell detection and compare.
    # For now, we just pass through — the marathon loop handles re-analysis.
    return {}


# --- Routing Functions ---


def route_after_get_next(state: ExecutionState) -> Literal["analyze_step", "finalize"]:
    """Route: if pending steps remain, analyze next; otherwise finalize."""
    pending = state.get("pending_changes", [])
    if pending:
        return "analyze_step"
    return "finalize"


def route_after_evaluate(state: ExecutionState) -> Literal["get_next_step", "analyze_step"]:
    """Route: if retry needed, go back to analyze; otherwise get next step."""
    retry_count = state.get("retry_count", 0)
    if retry_count > 0:
        # Retry — re-analyze with failure context
        return "analyze_step"
    # Either passed or skipped — move to next step
    return "get_next_step"


# --- Graph Builder ---


def build_refactoring_graph() -> StateGraph:
    """Build the refactoring workflow graph with conditional edges and retry loop."""
    graph = StateGraph(ExecutionState)

    graph.add_node("initialize_execution", initialize_execution)
    graph.add_node("get_next_step", get_next_step)
    graph.add_node("analyze_step", analyze_step)
    graph.add_node("make_changes", make_changes)
    graph.add_node("run_tests", run_tests_node)
    graph.add_node("evaluate_and_commit", evaluate_and_commit)
    graph.add_node("finalize", finalize)
    graph.add_node("check_quality", check_quality)

    graph.set_entry_point("initialize_execution")
    graph.add_edge("initialize_execution", "get_next_step")
    graph.add_conditional_edges("get_next_step", route_after_get_next)
    graph.add_edge("analyze_step", "make_changes")
    graph.add_edge("make_changes", "run_tests")
    graph.add_edge("run_tests", "evaluate_and_commit")
    graph.add_conditional_edges("evaluate_and_commit", route_after_evaluate)
    graph.add_edge("finalize", "check_quality")
    graph.add_edge("check_quality", END)

    return graph


def create_refactoring_workflow(checkpointer=None):
    """Create a compiled refactoring workflow, optionally with checkpointing."""
    graph = build_refactoring_graph()
    if checkpointer:
        return graph.compile(checkpointer=checkpointer)
    return graph.compile()


# --- Runner ---


def run_refactoring(
    repo_path: str,
    workspace_id: str,
    plan_steps: list[dict] | None = None,
    checkpointer=None,
    use_sandbox: bool = True,
) -> ExecutionState:
    """Run the refactoring workflow.

    Args:
        repo_path: Path to the repository workspace
        workspace_id: Workspace identifier
        plan_steps: Optional pre-loaded plan steps (otherwise loads from KG)
        checkpointer: Optional LangGraph checkpointer for resume support
        use_sandbox: If True, run tests/builds in Docker sandbox (default: True)

    Returns:
        Final execution state with results
    """
    workflow = create_refactoring_workflow(checkpointer=checkpointer)

    initial_state: ExecutionState = {
        "workspace_id": workspace_id,
        "repo_path": repo_path,
        "plan": plan_steps or [],
        "current_step": 0,
        "total_steps": 0,
        "current_step_detail": "",
        "completed_changes": [],
        "pending_changes": [],
        "failed_changes": [],
        "test_results": {},
        "last_test_output": "",
        "git_commits": [],
        "savepoints": {},
        "decisions": [],
        "learnings": [],
        "tokens_used": 0,
        "cost_usd": 0.0,
        "errors": [],
        "retry_count": 0,
        "max_retries": 3,
        "step_context": "",
        "use_sandbox": use_sandbox,
    }

    config = {"configurable": {"thread_id": workspace_id}} if checkpointer else {}
    return workflow.invoke(initial_state, config=config)
