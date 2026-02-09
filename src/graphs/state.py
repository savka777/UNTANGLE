"""LangGraph state definitions for UNTANGLE workflows."""

from typing import Literal, TypedDict


class WorkspaceState(TypedDict, total=False):
    """Top-level workspace state persisted across all phases."""

    workspace_id: str
    workspace_name: str
    repo_path: str
    repo_url: str
    current_phase: Literal["init", "analysis", "planning", "execution", "complete"]
    phase_progress: dict[str, float]  # phase_name -> 0.0-1.0
    config: dict  # workspace config


class AnalysisState(TypedDict, total=False):
    """State for the analysis workflow."""

    workspace_id: str
    repo_path: str  # Path to the repository being analyzed
    language: str  # Detected language: "java" or "unknown"
    files_analyzed: int
    total_files: int
    file_list: list[str]
    current_file: str

    # Results
    entities: list[dict]  # Serialized CodeEntity objects
    dependencies: dict[str, list[str]]  # entity_id -> [dependency_ids]
    smells: list[dict]  # Detected code smells
    complexity_scores: dict[str, float]  # file_path -> score

    # Summary
    analysis_summary: str
    refactoring_opportunities: list[dict]

    # Tracking
    tokens_used: int
    cost_usd: float
    errors: list[str]


class PlanningState(TypedDict, total=False):
    """State for the planning workflow."""

    workspace_id: str
    repo_path: str
    analysis_summary: str
    refactoring_opportunities: list[dict]

    # Plan
    proposed_plan: list[dict]  # List of RefactoringStep dicts
    plan_rationale: str
    estimated_effort: dict[str, str]  # step_id -> effort estimate
    risk_assessment: dict[str, str]  # step_id -> risk level

    # Approval
    plan_approved: bool
    plan_feedback: str  # Human feedback if rejected

    # Tracking
    tokens_used: int
    cost_usd: float


class ExecutionState(TypedDict, total=False):
    """State for the refactoring execution workflow."""

    workspace_id: str
    repo_path: str
    plan: list[dict]  # Approved refactoring steps
    retry_count: int
    max_retries: int
    step_context: str  # Context from previous attempt (e.g., failure info)
    use_sandbox: bool  # If True, run tests/builds in Docker sandbox

    # Progress
    current_step: int
    total_steps: int
    current_step_detail: str  # What the agent is doing right now

    # Results
    completed_changes: list[dict]  # Successfully applied changes
    pending_changes: list[dict]  # Not yet attempted
    failed_changes: list[dict]  # Failed and rolled back

    # Testing
    test_results: dict[str, dict]  # step_id -> {passed, failed, errors}
    last_test_output: str

    # Git
    git_commits: list[str]  # Commit hashes for each step
    savepoints: dict[str, str]  # savepoint_name -> commit_hash

    # Tracking
    decisions: list[dict]  # Serialized Decision objects
    learnings: list[dict]  # Serialized Learning objects
    tokens_used: int
    cost_usd: float
    errors: list[str]


class MarathonState(TypedDict, total=False):
    """State for the outer marathon loop that orchestrates full pipeline cycles."""

    workspace_id: str
    repo_path: str
    cycle_count: int
    max_cycles: int
    autonomous: bool
    quality_scores: list[dict]  # Per-cycle quality metrics
    quality_thresholds: dict  # Target thresholds
    status: Literal["running", "paused", "completed", "budget_exhausted"]
    total_tokens_used: int
    total_cost_usd: float


class UntangleState(TypedDict, total=False):
    """Combined top-level state for the full UNTANGLE pipeline."""

    # Workspace
    workspace: WorkspaceState

    # Phase states
    analysis: AnalysisState
    planning: PlanningState
    execution: ExecutionState

    # Global tracking
    total_tokens_used: int
    total_cost_usd: float
    started_at: str  # ISO timestamp
    last_checkpoint_at: str  # ISO timestamp
