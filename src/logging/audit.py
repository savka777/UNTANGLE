"""Decision audit log for UNTANGLE.

Provides a compact, structured audit trail of every decision made during refactoring.
Designed for post-hoc analysis and debugging.

Each entry is a single line JSON for easy parsing and grep-ability.
"""

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any


class DecisionType(str, Enum):
    """Types of decisions that can be logged."""

    # Planning phase
    PLAN_CREATE = "plan_create"          # Created refactoring plan
    PLAN_APPROVE = "plan_approve"        # User approved plan
    PLAN_MODIFY = "plan_modify"          # Modified plan based on feedback
    PLAN_REJECT = "plan_reject"          # Rejected plan

    # Execution phase
    STEP_START = "step_start"            # Started executing a step
    STEP_COMPLETE = "step_complete"      # Completed a step successfully
    STEP_FAIL = "step_fail"              # Step failed
    STEP_SKIP = "step_skip"              # Skipped a step
    STEP_RETRY = "step_retry"            # Retrying a step

    # Code changes
    FILE_CREATE = "file_create"          # Created a new file
    FILE_MODIFY = "file_modify"          # Modified an existing file
    FILE_DELETE = "file_delete"          # Deleted a file
    FILE_RENAME = "file_rename"          # Renamed a file

    # Git operations
    GIT_COMMIT = "git_commit"            # Made a commit
    GIT_ROLLBACK = "git_rollback"        # Rolled back changes
    GIT_SAVEPOINT = "git_savepoint"      # Created a savepoint
    GIT_DIFF = "git_diff"                # Captured diff before commit

    # Test operations
    TEST_RUN = "test_run"                # Ran tests
    TEST_PASS = "test_pass"              # Tests passed
    TEST_FAIL = "test_fail"              # Tests failed
    BUILD_FAIL = "build_fail"            # Build failed

    # Research/LLM
    LLM_QUERY = "llm_query"              # Queried LLM
    RESEARCH = "research"                # Researched a topic

    # Errors/Recovery
    ERROR = "error"                      # An error occurred
    RECOVERY = "recovery"                # Recovered from error


@dataclass
class AuditEntry:
    """A single audit log entry."""

    timestamp: str
    type: DecisionType
    agent: str
    action: str
    target: str = ""
    rationale: str = ""
    outcome: str = ""
    details: dict[str, Any] = field(default_factory=dict)
    parent_id: str | None = None  # For linking related decisions
    id: str = ""  # Unique ID for this entry

    def __post_init__(self):
        if not self.id:
            import uuid
            self.id = str(uuid.uuid4())[:8]

    def to_json(self) -> str:
        """Convert to compact JSON string."""
        data = {
            "ts": self.timestamp,
            "id": self.id,
            "type": self.type.value,
            "agent": self.agent,
            "action": self.action,
        }
        if self.target:
            data["target"] = self.target
        if self.rationale:
            data["why"] = self.rationale[:200]  # Truncate long rationales
        if self.outcome:
            data["outcome"] = self.outcome
        if self.details:
            data["details"] = self.details
        if self.parent_id:
            data["parent"] = self.parent_id
        return json.dumps(data, separators=(",", ":"))

    @classmethod
    def from_json(cls, json_str: str) -> "AuditEntry":
        """Parse from JSON string."""
        data = json.loads(json_str)
        return cls(
            timestamp=data["ts"],
            id=data.get("id", ""),
            type=DecisionType(data["type"]),
            agent=data["agent"],
            action=data["action"],
            target=data.get("target", ""),
            rationale=data.get("why", ""),
            outcome=data.get("outcome", ""),
            details=data.get("details", {}),
            parent_id=data.get("parent"),
        )


class AuditLog:
    """Audit log for tracking all decisions.

    Usage:
        audit = AuditLog("workspaces/myrepo/audit.jsonl")

        # Log a decision
        audit.log(
            type=DecisionType.STEP_START,
            agent="refactoring",
            action="extract_method",
            target="Mongobee.java:execute",
            rationale="Method too long (150 lines)",
        )

        # Get summary
        print(audit.summary())

        # Replay decisions
        for entry in audit.entries():
            print(entry)
    """

    def __init__(self, log_path: str | Path) -> None:
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._current_step_id: str | None = None

    def _now(self) -> str:
        return datetime.now(timezone.utc).strftime("%H:%M:%S")

    def log(
        self,
        type: DecisionType,
        agent: str,
        action: str,
        target: str = "",
        rationale: str = "",
        outcome: str = "",
        details: dict[str, Any] | None = None,
        parent_id: str | None = None,
    ) -> str:
        """Log a decision and return its ID."""
        entry = AuditEntry(
            timestamp=self._now(),
            type=type,
            agent=agent,
            action=action,
            target=target,
            rationale=rationale,
            outcome=outcome,
            details=details or {},
            parent_id=parent_id or self._current_step_id,
        )

        with open(self.log_path, "a") as f:
            f.write(entry.to_json() + "\n")

        return entry.id

    def log_step_start(
        self,
        step_num: int,
        action: str,
        target: str,
        rationale: str = "",
    ) -> str:
        """Log the start of a refactoring step. Returns step ID for linking."""
        step_id = self.log(
            type=DecisionType.STEP_START,
            agent="refactoring",
            action=action,
            target=target,
            rationale=rationale,
            details={"step": step_num},
        )
        self._current_step_id = step_id
        return step_id

    def log_step_complete(self, step_id: str, summary: str = "") -> None:
        """Log successful completion of a step."""
        self.log(
            type=DecisionType.STEP_COMPLETE,
            agent="refactoring",
            action="complete",
            outcome=summary,
            parent_id=step_id,
        )
        self._current_step_id = None

    def log_step_fail(self, step_id: str, error: str, attempt: int = 0) -> None:
        """Log step failure."""
        self.log(
            type=DecisionType.STEP_FAIL,
            agent="refactoring",
            action="fail",
            outcome=error[:200],
            details={"attempt": attempt},
            parent_id=step_id,
        )

    def log_file_change(
        self,
        change_type: DecisionType,
        file_path: str,
        summary: str = "",
    ) -> None:
        """Log a file change."""
        self.log(
            type=change_type,
            agent="refactoring",
            action=change_type.value.split("_")[1],  # "create", "modify", etc.
            target=file_path,
            rationale=summary,
        )

    def log_test_result(
        self,
        passed: bool,
        tests_run: int = 0,
        failures: int = 0,
        error_summary: str = "",
    ) -> None:
        """Log test execution result."""
        self.log(
            type=DecisionType.TEST_PASS if passed else DecisionType.TEST_FAIL,
            agent="test-runner",
            action="test",
            outcome="passed" if passed else "failed",
            details={
                "tests": tests_run,
                "failures": failures,
                "error": error_summary[:100] if error_summary else "",
            },
        )

    def log_llm_decision(
        self,
        agent: str,
        query_summary: str,
        response_summary: str,
        tokens: int = 0,
        cost: float = 0,
    ) -> None:
        """Log an LLM query and its decision."""
        self.log(
            type=DecisionType.LLM_QUERY,
            agent=agent,
            action="query",
            rationale=query_summary[:100],
            outcome=response_summary[:100],
            details={"tokens": tokens, "cost": round(cost, 4)},
        )

    def log_git_diff(
        self,
        diff_content: str,
        step_action: str = "",
        step_target: str = "",
    ) -> None:
        """Log git diff before a commit. Stores truncated version in audit, full in separate file."""
        # Store truncated diff in audit log
        self.log(
            type=DecisionType.GIT_DIFF,
            agent="refactoring",
            action="diff",
            target=step_target,
            rationale=step_action,
            details={
                "diff_preview": diff_content[:500],
                "diff_lines": diff_content.count("\n"),
                "diff_bytes": len(diff_content),
            },
        )

        # Store full diff in separate file for complete audit trail
        if diff_content:
            diff_dir = self.log_path.parent / "diffs"
            diff_dir.mkdir(exist_ok=True)
            timestamp = datetime.now(timezone.utc).strftime("%H%M%S")
            safe_target = step_target.replace("/", "_").replace(".", "_")[:50]
            diff_file = diff_dir / f"{timestamp}_{step_action}_{safe_target}.diff"
            with open(diff_file, "w") as f:
                f.write(f"# {step_action}: {step_target}\n")
                f.write(f"# Timestamp: {datetime.now(timezone.utc).isoformat()}\n\n")
                f.write(diff_content)

    def log_test_failure(
        self,
        step_id: str,
        step_action: str,
        step_target: str,
        full_output: str,
        attempt: int = 1,
    ) -> None:
        """Log test failure with full output preserved in separate file."""
        # Store truncated version in audit
        self.log(
            type=DecisionType.TEST_FAIL,
            agent="test-runner",
            action=step_action,
            target=step_target,
            outcome=f"attempt {attempt}",
            details={
                "error_preview": full_output[:300],
                "output_lines": full_output.count("\n"),
            },
            parent_id=step_id,
        )

        # Store full output in separate file
        if full_output:
            failures_dir = self.log_path.parent / "test_failures"
            failures_dir.mkdir(exist_ok=True)
            timestamp = datetime.now(timezone.utc).strftime("%H%M%S")
            safe_target = step_target.replace("/", "_").replace(".", "_")[:50]
            failure_file = failures_dir / f"{timestamp}_{step_action}_{safe_target}_attempt{attempt}.log"
            with open(failure_file, "w") as f:
                f.write(f"# Step: {step_action} -> {step_target}\n")
                f.write(f"# Attempt: {attempt}\n")
                f.write(f"# Timestamp: {datetime.now(timezone.utc).isoformat()}\n\n")
                f.write(full_output)

    def entries(self) -> list[AuditEntry]:
        """Read all entries from the log."""
        if not self.log_path.exists():
            return []

        entries = []
        with open(self.log_path) as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        entries.append(AuditEntry.from_json(line))
                    except Exception:
                        pass
        return entries

    def summary(self) -> dict[str, Any]:
        """Generate a summary of the audit log."""
        entries = self.entries()
        if not entries:
            return {"total_entries": 0}

        by_type: dict[str, int] = {}
        by_agent: dict[str, int] = {}
        by_outcome: dict[str, int] = {}

        for entry in entries:
            by_type[entry.type.value] = by_type.get(entry.type.value, 0) + 1
            by_agent[entry.agent] = by_agent.get(entry.agent, 0) + 1
            if entry.outcome:
                by_outcome[entry.outcome] = by_outcome.get(entry.outcome, 0) + 1

        return {
            "total_entries": len(entries),
            "by_type": by_type,
            "by_agent": by_agent,
            "by_outcome": by_outcome,
            "first_entry": entries[0].timestamp if entries else None,
            "last_entry": entries[-1].timestamp if entries else None,
        }

    def replay(self, verbose: bool = False) -> None:
        """Print a human-readable replay of the audit log."""
        entries = self.entries()
        current_step: str | None = None

        for entry in entries:
            if entry.type == DecisionType.STEP_START:
                current_step = entry.id
                print(f"\n[{entry.timestamp}] STEP START: {entry.action} -> {entry.target}")
                if entry.rationale and verbose:
                    print(f"           Why: {entry.rationale}")
            elif entry.type == DecisionType.STEP_COMPLETE:
                print(f"[{entry.timestamp}]   COMPLETE: {entry.outcome}")
                current_step = None
            elif entry.type == DecisionType.STEP_FAIL:
                print(f"[{entry.timestamp}]   FAIL: {entry.outcome}")
            elif entry.type in (DecisionType.FILE_CREATE, DecisionType.FILE_MODIFY):
                print(f"[{entry.timestamp}]     {entry.type.value}: {entry.target}")
            elif entry.type == DecisionType.GIT_COMMIT:
                print(f"[{entry.timestamp}]   COMMIT: {entry.target}")
            elif entry.type == DecisionType.TEST_FAIL:
                details = entry.details
                print(f"[{entry.timestamp}]   TEST FAIL: {details.get('failures', '?')} failures")
                if details.get("error") and verbose:
                    print(f"           Error: {details['error']}")
            elif entry.type == DecisionType.LLM_QUERY and verbose:
                print(f"[{entry.timestamp}]   LLM: {entry.rationale[:50]}...")


def create_audit_log(workspace_path: str | Path) -> AuditLog:
    """Create an audit log for a workspace."""
    path = Path(workspace_path) / "audit.jsonl"
    return AuditLog(path)
