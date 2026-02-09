"""Structured logging system for UNTANGLE."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from loguru import logger as _loguru_logger
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()


class SessionLog:
    """Full narrative log of an UNTANGLE session for debugging.

    Writes a human-readable session_debug.log file that captures the complete
    story of what happened: LLM reasoning, tool calls, decisions, and outcomes.
    """

    def __init__(self, workspace_path: str):
        self.log_path = Path(workspace_path) / "session_debug.log"
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._write(f"\n{'='*80}\nUNTANGLE SESSION STARTED: {datetime.now().isoformat()}\n{'='*80}\n")

    def _write(self, text: str) -> None:
        """Append text to the session log."""
        try:
            with open(self.log_path, "a") as f:
                f.write(text)
        except Exception:
            pass  # Best effort - don't break the run

    def log_phase(self, phase: str) -> None:
        """Log a phase transition."""
        self._write(f"\n>>> ENTERING PHASE: {phase.upper()}\n")

    def log_llm_thinking(
        self,
        agent: str,
        reasoning: str,
        tool_calls: list[str] | None = None,
        context: str = "",
        iteration: int | None = None,
    ) -> None:
        """Log LLM reasoning and intended actions."""
        iter_str = f" (iteration {iteration})" if iteration is not None else ""
        tools_str = f"\nPLANNING TO CALL: {', '.join(tool_calls)}" if tool_calls else ""

        self._write(f"""
--- LLM THINKING ({agent}){iter_str} ---
CONTEXT: {context or 'N/A'}

REASONING:
{reasoning}
{tools_str}
---
""")

    def log_tool_call(
        self,
        tool: str,
        args: dict[str, Any],
        result: str,
        reasoning: str = "",
        success: bool = True,
    ) -> None:
        """Log a tool invocation with context."""
        status = "SUCCESS" if success else "FAILED"
        args_str = json.dumps(args, indent=2, default=str)
        # Truncate long results but keep enough for debugging
        result_preview = result[:2000] + "..." if len(result) > 2000 else result

        self._write(f"""
TOOL: {tool} [{status}]
WHY: {reasoning or 'N/A'}
ARGS:
{args_str}
RESULT:
{result_preview}
""")

    def log_iteration(self, iteration: int, action: str, outcome: str) -> None:
        """Log a tool loop iteration summary."""
        self._write(f"[Iteration {iteration}] {action} -> {outcome}\n")

    def log_test_result(self, passed: bool, details: str, next_action: str) -> None:
        """Log test execution results and next steps."""
        status = "PASSED" if passed else "FAILED"
        self._write(f"""
TEST {status}:
{details[:1500] if len(details) > 1500 else details}

NEXT: {next_action}
""")

    def log_decision(self, action: str, target: str, rationale: str, outcome: str) -> None:
        """Log a refactoring decision."""
        self._write(f"""
DECISION: {action} -> {target}
RATIONALE: {rationale}
OUTCOME: {outcome}
""")

    def log_cycle_summary(
        self,
        cycle: int,
        completed: int,
        failed: int,
        quality_score: int,
        initial_score: int,
    ) -> None:
        """Log end-of-cycle summary."""
        reduction = ((initial_score - quality_score) / initial_score * 100) if initial_score > 0 else 0
        self._write(f"""
{'='*40}
CYCLE {cycle} COMPLETE
Steps completed: {completed}
Steps failed: {failed}
Smells remaining: {quality_score} (was {initial_score}, {reduction:.1f}% reduction)
{'='*40}
""")

# Dashboard integration — when active, console.print is suppressed and events are routed
_dashboard_active: bool = False

# Module-level session log singleton — shared across all Logger instances
_session_log: SessionLog | None = None


def set_dashboard_active(active: bool) -> None:
    """Toggle dashboard mode. When active, Logger suppresses console.print and publishes events."""
    global _dashboard_active
    _dashboard_active = active


def init_session_log(workspace_path: str) -> None:
    """Initialize the shared session debug log for narrative logging.

    This is a module-level function so all Logger instances share the same session log.
    """
    global _session_log
    _session_log = SessionLog(workspace_path)


def _short_path(path: str, max_len: int = 60) -> str:
    """Shorten a path for display, keeping the filename visible."""
    if not path or len(path) <= max_len:
        return path
    # Keep filename + some parent dirs
    parts = Path(path).parts
    if len(parts) <= 2:
        return path
    return ".../" + "/".join(parts[-3:])


class Logger:
    """Structured logger for UNTANGLE operations, LLM calls, and decisions."""

    def __init__(
        self,
        name: str = "untangle",
        log_file: str | None = None,
        log_level: str = "INFO",
        json_log_file: str | None = None,
    ) -> None:
        self.name = name
        self.log_level = log_level
        self._stats = {
            "total_tokens_in": 0,
            "total_tokens_out": 0,
            "total_cost": 0.0,
            "total_llm_calls": 0,
            "total_decisions": 0,
            "total_tool_calls": 0,
        }

        # Current step context for richer logging
        self._current_step: dict[str, Any] = {}

        # Configure loguru
        _loguru_logger.remove()  # Remove default handler

        # Console handler (pretty)
        _loguru_logger.add(
            lambda msg: None,  # We use Rich for console output
            level=log_level,
        )

        # File handler (structured text)
        if log_file:
            Path(log_file).parent.mkdir(parents=True, exist_ok=True)
            _loguru_logger.add(
                log_file,
                level=log_level,
                format="{time:YYYY-MM-DD HH:mm:ss} | {level:<8} | {name} | {message}",
                rotation="10 MB",
            )

        # JSON log file
        self._json_log_path: Path | None = None
        if json_log_file:
            self._json_log_path = Path(json_log_file)
            self._json_log_path.parent.mkdir(parents=True, exist_ok=True)

        self._logger = _loguru_logger.bind(component=name)

    def _write_json_entry(self, entry: dict[str, Any]) -> None:
        """Append a JSON log entry to the JSON log file."""
        if self._json_log_path is None:
            return
        with open(self._json_log_path, "a") as f:
            f.write(json.dumps(entry, default=str) + "\n")

    def _timestamp(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def _time_str(self) -> str:
        """Get current time as HH:MM:SS for display."""
        return datetime.now().strftime("%H:%M:%S")

    def _publish(self, event_type_str: str, **data: Any) -> None:
        """Publish a dashboard event if subscribers exist. Fast no-op otherwise."""
        if not _dashboard_active:
            return
        from src.cli.events import DashboardEvent, EventBus, EventType
        bus = EventBus()
        if not bus.has_subscribers:
            return
        try:
            etype = EventType(event_type_str)
        except ValueError:
            etype = EventType.INFO
        bus.publish(DashboardEvent(type=etype, data=data))

    # --- Step context ---

    def set_step_context(
        self,
        step_num: int,
        total_steps: int,
        action: str,
        target: str,
        description: str = ""
    ) -> None:
        """Set current step context for richer logging."""
        self._current_step = {
            "num": step_num,
            "total": total_steps,
            "action": action,
            "target": target,
            "description": description,
        }
        self._publish(
            "step_update",
            step_number=step_num,
            total_steps=total_steps,
            action=action,
            target=target,
        )

    def clear_step_context(self) -> None:
        """Clear step context."""
        self._current_step = {}

    # --- Standard log levels ---

    def debug(self, message: str, **kwargs: Any) -> None:
        self._logger.debug(message, **kwargs)

    def info(self, message: str, **kwargs: Any) -> None:
        self._logger.info(message, **kwargs)
        if not _dashboard_active:
            console.print(f"[dim]{self.name}[/dim] {message}")
        self._publish("info", message=message, agent=self.name)

    def warning(self, message: str, **kwargs: Any) -> None:
        self._logger.warning(message, **kwargs)
        if not _dashboard_active:
            console.print(f"[yellow]{self.name}[/yellow] [yellow]{message}[/yellow]")
        self._publish("warning", message=message, agent=self.name)

    def error(self, message: str, **kwargs: Any) -> None:
        self._logger.error(message, **kwargs)
        if not _dashboard_active:
            console.print(f"[red bold]{self.name}[/red bold] [red]{message}[/red]")
        self._publish("error", message=message, agent=self.name)

    # --- Step logging (the important stuff) ---

    def log_step_start(
        self,
        step_num: int,
        total_steps: int,
        action: str,
        target: str,
        description: str = "",
    ) -> None:
        """Log the start of a refactoring step - THIS IS WHAT HUMANS CARE ABOUT."""
        self.set_step_context(step_num, total_steps, action, target, description)

        target_short = _short_path(target)

        if not _dashboard_active:
            console.print()
            console.print(f"[bold cyan]STEP {step_num}/{total_steps}[/bold cyan] [bold]{action}[/bold] -> {target_short}")
            if description:
                console.print(f"  [dim]{description}[/dim]")

        self._logger.info(f"Step {step_num}/{total_steps}: {action} -> {target}")
        self._write_json_entry({
            "type": "step_start",
            "timestamp": self._timestamp(),
            "step_num": step_num,
            "total_steps": total_steps,
            "action": action,
            "target": target,
            "description": description,
        })

    def log_step_complete(self, commit_hash: str = "") -> None:
        """Log successful completion of a step."""
        step = self._current_step
        if not _dashboard_active:
            if commit_hash:
                console.print(f"  [green]COMMITTED[/green] {commit_hash[:8]}")
            else:
                console.print(f"  [green]DONE[/green]")

        self._write_json_entry({
            "type": "step_complete",
            "timestamp": self._timestamp(),
            "step_num": step.get("num"),
            "commit": commit_hash,
        })
        self.clear_step_context()

    def log_step_failed(self, reason: str, attempt: int = 0, max_attempts: int = 3) -> None:
        """Log step failure with the actual reason."""
        step = self._current_step
        if not _dashboard_active:
            if attempt > 0:
                console.print(f"  [red]FAILED[/red] (attempt {attempt}/{max_attempts})")
            else:
                console.print(f"  [red]FAILED[/red]")
            # Show the actual reason - this is what humans need!
            reason_lines = reason.strip().split('\n')
            for line in reason_lines[:5]:  # First 5 lines of error
                console.print(f"    [red]{line}[/red]")
            if len(reason_lines) > 5:
                console.print(f"    [dim]... ({len(reason_lines) - 5} more lines)[/dim]")

        self._write_json_entry({
            "type": "step_failed",
            "timestamp": self._timestamp(),
            "step_num": step.get("num"),
            "reason": reason,
            "attempt": attempt,
        })
        self._publish("error", message=f"Step failed: {reason[:200]}")

    # --- LLM logging ---

    def log_llm_call(
        self,
        agent: str,
        prompt: str,
        response: str,
        tokens_in: int,
        tokens_out: int,
        cost: float,
        duration_ms: float,
        model: str = "gemini-3-pro-preview",
    ) -> None:
        """Log an LLM API call with full details."""
        self._stats["total_tokens_in"] += tokens_in
        self._stats["total_tokens_out"] += tokens_out
        self._stats["total_cost"] += cost
        self._stats["total_llm_calls"] += 1

        entry = {
            "type": "llm_call",
            "timestamp": self._timestamp(),
            "agent": agent,
            "model": model,
            "prompt_preview": prompt[:500] + "..." if len(prompt) > 500 else prompt,
            "response_preview": response[:500] + "..." if len(response) > 500 else response,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "cost": round(cost, 6),
            "duration_ms": round(duration_ms, 1),
        }

        self._logger.info(
            f"LLM call: agent={agent} model={model} "
            f"tokens={tokens_in}+{tokens_out} cost=${cost:.4f} "
            f"duration={duration_ms:.0f}ms"
        )
        self._write_json_entry(entry)

        if not _dashboard_active:
            # Show what the LLM is doing, not just stats
            secs = duration_ms / 1000
            console.print(
                f"  [cyan]THINKING[/cyan] ({secs:.1f}s, ${cost:.4f})"
            )
            # Show first line of response as summary (often the decision)
            if response:
                first_line = response.strip().split('\n')[0][:100]
                if first_line:
                    console.print(f"    [dim]-> {first_line}[/dim]")

        # Publish FULL prompt/response for web observatory (not truncated)
        self._publish(
            "llm_call", agent=agent, model=model,
            prompt=prompt,
            response=response,
            tokens_in=tokens_in, tokens_out=tokens_out,
            cost=cost, duration_ms=duration_ms,
        )

    def log_decision(
        self,
        action: str,
        target: str,
        rationale: str,
        outcome: str = "pending",
        agent: str = "system",
        affected_entities: list[str] | None = None,
    ) -> None:
        """Log a refactoring decision with rationale."""
        self._stats["total_decisions"] += 1

        entry = {
            "type": "decision",
            "timestamp": self._timestamp(),
            "agent": agent,
            "action": action,
            "target": target,
            "rationale": rationale,
            "outcome": outcome,
            "affected_entities": affected_entities or [],
        }

        self._logger.info(f"Decision: {action} on {target} -> {outcome}")
        self._write_json_entry(entry)

        if not _dashboard_active:
            console.print(
                f"  [green]DECIDED[/green] {action} -> [bold]{_short_path(target)}[/bold]"
            )
            if rationale:
                console.print(f"    [dim]{rationale[:100]}[/dim]")
        self._publish(
            "decision", agent=agent, action=action,
            target=target, outcome=outcome, rationale=rationale,
        )

    def log_tool_call(
        self,
        tool_name: str,
        args: dict[str, Any] | None = None,
        result_preview: str = "",
        duration_ms: float = 0,
        success: bool = True,
        error_message: str = "",
    ) -> None:
        """Log a tool invocation with useful context."""
        self._stats["total_tool_calls"] += 1
        args = args or {}

        entry = {
            "type": "tool_call",
            "timestamp": self._timestamp(),
            "tool": tool_name,
            "args": args,
            "result_preview": result_preview[:500],
            "duration_ms": round(duration_ms, 1),
            "success": success,
            "error": error_message,
        }

        self._logger.info(f"Tool: {tool_name} -> {'success' if success else 'failure'}")
        self._write_json_entry(entry)

        if not _dashboard_active:
            # Build a useful description based on tool type
            desc = self._format_tool_description(tool_name, args, result_preview, success, error_message)

            if success:
                console.print(f"  [dim]{desc}[/dim]")
            else:
                console.print(f"  [red]{desc}[/red]")
                if error_message:
                    # Show first 2 lines of error
                    for line in error_message.strip().split('\n')[:2]:
                        console.print(f"    [red]{line[:100]}[/red]")

        self._publish(
            "tool_call",
            tool=tool_name,
            args=args,
            result=result_preview,
            success=success,
            error=error_message,
            duration_ms=duration_ms,
        )

    def _format_tool_description(
        self,
        tool_name: str,
        args: dict[str, Any],
        result: str,
        success: bool,
        error: str,
    ) -> str:
        """Format tool call as human-readable description."""
        status = "OK" if success else "FAIL"

        # File operations - show the path
        if tool_name == "read_file":
            path = args.get("path", args.get("file_path", "?"))
            return f"READ {_short_path(path)}"

        if tool_name == "write_file":
            path = args.get("path", args.get("file_path", "?"))
            return f"WRITE {_short_path(path)}"

        if tool_name == "apply_diff":
            path = args.get("path", args.get("file_path", "?"))
            return f"PATCH {_short_path(path)}"

        # Search - show query and result count
        if tool_name == "search_code":
            query = args.get("query", args.get("pattern", "?"))[:30]
            # Try to extract match count from result
            if "matches" in result.lower() or "found" in result.lower():
                return f"SEARCH '{query}' -> {result[:40]}"
            return f"SEARCH '{query}'"

        # Tests - show what's being tested
        if tool_name == "run_tests":
            scope = args.get("scope", args.get("test_class", "all"))
            if not success:
                return f"TEST {scope} -> FAILED"
            return f"TEST {scope} -> passed"

        if tool_name == "compile_java":
            return f"COMPILE -> {status}"

        # Git operations
        if tool_name == "git_commit":
            msg = args.get("message", "")[:40]
            return f"COMMIT '{msg}'"

        if tool_name == "git_status":
            return "GIT STATUS"

        # File structure
        if tool_name == "get_file_structure":
            path = args.get("path", ".")
            return f"LIST {_short_path(path)}"

        # Research
        if tool_name == "research_topic":
            query = args.get("query", "?")[:40]
            if not success:
                return f"RESEARCH '{query}' -> FAILED: {error[:50]}"
            return f"RESEARCH '{query}'"

        # Default
        return f"{tool_name.upper()} -> {status}"

    def log_test_result(
        self,
        passed: bool,
        tests_run: int = 0,
        tests_failed: int = 0,
        failure_output: str = "",
        scope: str = "",
    ) -> None:
        """Log test results with actual failure info."""
        if not _dashboard_active:
            if passed:
                console.print(f"  [green]TESTS PASSED[/green] ({tests_run} tests)")
            else:
                console.print(f"  [red]TESTS FAILED[/red] ({tests_failed}/{tests_run} failed)")
                if failure_output:
                    # Show the actual failure - this is crucial!
                    console.print(f"  [red]Failure output:[/red]")
                    lines = failure_output.strip().split('\n')
                    # Find the most relevant lines (assertions, exceptions)
                    relevant = []
                    for line in lines:
                        if any(kw in line.lower() for kw in ['assert', 'error', 'exception', 'expected', 'actual', 'fail']):
                            relevant.append(line)

                    # Show relevant lines, or first few if none found
                    to_show = relevant[:5] if relevant else lines[:5]
                    for line in to_show:
                        console.print(f"    [red]{line[:120]}[/red]")

        self._write_json_entry({
            "type": "test_result",
            "timestamp": self._timestamp(),
            "passed": passed,
            "tests_run": tests_run,
            "tests_failed": tests_failed,
            "scope": scope,
            "failure_output": failure_output[:2000],
        })

        if not passed:
            self._publish("error", message=f"Tests failed: {tests_failed}/{tests_run}")

    def log_phase_change(self, from_phase: str, to_phase: str) -> None:
        """Log a workflow phase transition."""
        entry = {
            "type": "phase_change",
            "timestamp": self._timestamp(),
            "from_phase": from_phase,
            "to_phase": to_phase,
        }

        self._logger.info(f"Phase: {from_phase} -> {to_phase}")
        self._write_json_entry(entry)

        if not _dashboard_active:
            console.print()
            console.print(f"[bold blue]>>> {to_phase.upper()}[/bold blue]")
            console.print()
        self._publish("phase_change", from_phase=from_phase, to_phase=to_phase)

    def log_file_read(self, path: str, lines: int = 0) -> None:
        """Log a file read operation for the web observatory."""
        self._publish("file_read", path=path, lines=lines)

    def log_file_write(self, path: str, action: str = "write", lines_changed: int = 0) -> None:
        """Log a file write/modify operation for the web observatory."""
        self._publish("file_write", path=path, action=action, lines_changed=lines_changed)

    # --- Session Debug Log ---

    def init_session_log(self, workspace_path: str) -> None:
        """Initialize the shared session debug log for narrative logging."""
        init_session_log(workspace_path)  # Call module-level function

    def log_llm_reasoning(
        self,
        iteration: int,
        reasoning: str,
        tool_calls: list[str] | None = None,
        context: str = "",
    ) -> None:
        """Log LLM's reasoning and intended actions.

        This captures the AI's "thinking" - what it decided and why - which is
        crucial for understanding the refactoring narrative.
        """
        tool_calls = tool_calls or []

        # Console output (for dashboard)
        if not _dashboard_active:
            console.print()
            console.print(f"[bold magenta]LLM THINKING (iteration {iteration}):[/bold magenta]")
            # Show reasoning preview
            reasoning_preview = reasoning[:500] + "..." if len(reasoning) > 500 else reasoning
            console.print(f"[dim]{reasoning_preview}[/dim]")
            if tool_calls:
                console.print(f"[cyan]Planning to call:[/cyan] {', '.join(tool_calls)}")

        # Publish to dashboard/web
        self._publish(
            "llm_reasoning",
            iteration=iteration,
            reasoning=reasoning,
            tool_calls=tool_calls,
            context=context,
        )

        # Session debug log (always written)
        if _session_log:
            _session_log.log_llm_thinking(
                agent=self.name,
                reasoning=reasoning,
                tool_calls=tool_calls,
                context=context,
                iteration=iteration,
            )

        # Also write to JSON log
        self._write_json_entry({
            "type": "llm_reasoning",
            "timestamp": self._timestamp(),
            "iteration": iteration,
            "reasoning": reasoning,
            "tool_calls": tool_calls,
            "context": context,
        })

    def log_tool_result_narrative(
        self,
        tool_name: str,
        args: dict[str, Any],
        result: str,
        success: bool,
        reasoning: str = "",
        next_action: str = "",
    ) -> None:
        """Log tool result with narrative context.

        This provides the "story" of what happened: why the tool was called,
        what it returned, and what will happen next.
        """
        # Console output
        if not _dashboard_active:
            status = "[green]SUCCESS[/green]" if success else "[red]FAILED[/red]"
            console.print(f"  {tool_name}: {status}")
            if reasoning:
                console.print(f"    [dim]Why: {reasoning}[/dim]")
            # Show result preview
            result_preview = result[:200] + "..." if len(result) > 200 else result
            console.print(f"    [dim]Result: {result_preview}[/dim]")
            if next_action:
                console.print(f"    [cyan]Next: {next_action}[/cyan]")

        # Publish iteration update
        self._publish(
            "iteration_update",
            tool=tool_name,
            success=success,
            reasoning=reasoning,
            result_preview=result[:500],
            next_action=next_action,
        )

        # Session debug log
        if _session_log:
            _session_log.log_tool_call(
                tool=tool_name,
                args=args,
                result=result,
                reasoning=reasoning,
                success=success,
            )

    def log_iteration_summary(
        self,
        iteration: int,
        action: str,
        outcome: str,
    ) -> None:
        """Log a brief iteration summary for the narrative."""
        if not _dashboard_active:
            console.print(f"  [bold]Iteration {iteration}:[/bold] {action} -> {outcome}")

        if _session_log:
            _session_log.log_iteration(iteration, action, outcome)

        self._write_json_entry({
            "type": "iteration_summary",
            "timestamp": self._timestamp(),
            "iteration": iteration,
            "action": action,
            "outcome": outcome,
        })

    def log_narrative(self, message: str, level: str = "info") -> None:
        """Log a narrative message that tells the story of what's happening."""
        if not _dashboard_active:
            if level == "info":
                console.print(f"[blue]→[/blue] {message}")
            elif level == "success":
                console.print(f"[green]✓[/green] {message}")
            elif level == "warning":
                console.print(f"[yellow]![/yellow] {message}")
            elif level == "error":
                console.print(f"[red]✗[/red] {message}")

        self._publish("info", message=message, level=level)

        if _session_log:
            _session_log._write(f"[{level.upper()}] {message}\n")

    # --- Stats ---

    @property
    def stats(self) -> dict[str, Any]:
        return dict(self._stats)

    def print_stats(self) -> None:
        """Print a summary table of logging statistics."""
        table = Table(title="Session Statistics")
        table.add_column("Metric", style="cyan")
        table.add_column("Value", justify="right")

        table.add_row("LLM Calls", str(self._stats["total_llm_calls"]))
        table.add_row("Tokens In", f"{self._stats['total_tokens_in']:,}")
        table.add_row("Tokens Out", f"{self._stats['total_tokens_out']:,}")
        table.add_row("Total Cost", f"${self._stats['total_cost']:.4f}")
        table.add_row("Decisions", str(self._stats["total_decisions"]))
        table.add_row("Tool Calls", str(self._stats["total_tool_calls"]))

        console.print(table)
