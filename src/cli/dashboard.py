"""Live TUI dashboard for UNTANGLE marathon runs."""

from __future__ import annotations

import time
from collections import deque
from datetime import datetime, timezone
from typing import Any

from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.progress_bar import ProgressBar
from rich.table import Table
from rich.text import Text

from src.cli.events import DashboardEvent, EventBus, EventType
from src.logging.logger import set_dashboard_active

# Max activity log entries to display
MAX_ACTIVITY_ENTRIES = 20


class Dashboard:
    """Live TUI dashboard — used as a context manager around marathon execution.

    Usage::

        with Dashboard() as dash:
            run_marathon(...)
    """

    def __init__(self) -> None:
        self._console = Console()
        self._live: Live | None = None
        self._bus = EventBus()

        # State
        self._start_time = time.monotonic()
        self._cycle: int = 0
        self._max_cycles: int = 0
        self._phase: str = "initializing"
        self._activity: deque[tuple[datetime, str, str]] = deque(maxlen=MAX_ACTIVITY_ENTRIES)

        # Counters
        self._llm_calls: int = 0
        self._tool_calls: int = 0
        self._decisions: int = 0
        self._total_tokens: int = 0
        self._total_cost: float = 0.0

        # Current operation
        self._current_step: str = ""
        self._current_target: str = ""
        self._current_retry: int = 0

        # Plan steps for display
        self._plan_steps: list[dict[str, Any]] = []

    def __enter__(self) -> Dashboard:
        set_dashboard_active(True)
        self._bus.subscribe(self.on_event)
        self._start_time = time.monotonic()
        self._live = Live(
            self._build_layout(),
            console=self._console,
            refresh_per_second=4,
            screen=False,
        )
        self._live.__enter__()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if self._live:
            self._live.__exit__(exc_type, exc_val, exc_tb)
            self._live = None
        self._bus.unsubscribe(self.on_event)
        set_dashboard_active(False)

        # Print final summary to console
        self._console.print()
        self._console.print(Panel(
            f"Cycles: {self._cycle} | LLM calls: {self._llm_calls} | "
            f"Tool calls: {self._tool_calls} | Decisions: {self._decisions} | "
            f"Cost: ${self._total_cost:.4f} | "
            f"Runtime: {self._elapsed_str()}",
            title="Dashboard Summary",
            border_style="green",
        ))

    def on_event(self, event: DashboardEvent) -> None:
        """Handle incoming dashboard event."""
        d = event.data
        ts = event.timestamp

        if event.type == EventType.LLM_CALL:
            self._llm_calls += 1
            self._total_tokens += d.get("tokens_in", 0) + d.get("tokens_out", 0)
            self._total_cost += d.get("cost", 0.0)
            agent = d.get("agent", "?")
            self._add_activity(ts, "LLM", f"{agent} ({d.get('tokens_in', 0)}+{d.get('tokens_out', 0)} tok, ${d.get('cost', 0):.4f})")

        elif event.type == EventType.TOOL_CALL:
            self._tool_calls += 1
            ok = "OK" if d.get("success") else "FAIL"
            self._add_activity(ts, "TOOL", f"{d.get('tool', '?')} {ok} ({d.get('duration_ms', 0):.0f}ms)")

        elif event.type == EventType.DECISION:
            self._decisions += 1
            self._add_activity(ts, "DECISION", f"{d.get('action', '?')} -> {d.get('target', '?')}")

        elif event.type == EventType.PHASE_CHANGE:
            self._phase = d.get("to_phase", self._phase)
            self._add_activity(ts, "PHASE", f"{d.get('from_phase', '?')} -> {d.get('to_phase', '?')}")

        elif event.type == EventType.INFO:
            self._add_activity(ts, "INFO", d.get("message", ""))

        elif event.type == EventType.WARNING:
            self._add_activity(ts, "WARN", d.get("message", ""))

        elif event.type == EventType.ERROR:
            self._add_activity(ts, "ERROR", d.get("message", ""))

        elif event.type == EventType.BUDGET_ALERT:
            self._add_activity(ts, "BUDGET", f"Alert: {d.get('threshold', '?')}% used")

        elif event.type == EventType.CYCLE_UPDATE:
            self._cycle = d.get("cycle", self._cycle)
            self._max_cycles = d.get("max_cycles", self._max_cycles)
            self._plan_steps = d.get("plan_steps", self._plan_steps)

        elif event.type == EventType.STEP_UPDATE:
            self._current_step = d.get("step_name", self._current_step)
            self._current_target = d.get("target", self._current_target)
            self._current_retry = d.get("retry", 0)
            status = d.get("status", "")
            if status:
                self._add_activity(ts, "STEP", f"{self._current_step}: {status}")
                # Update plan step status
                for ps in self._plan_steps:
                    if ps.get("target") == self._current_target:
                        ps["_status"] = status
                        break

        self._refresh()

    def _add_activity(self, ts: datetime, tag: str, message: str) -> None:
        self._activity.append((ts, tag, message))

    def _refresh(self) -> None:
        if self._live:
            self._live.update(self._build_layout())

    def _elapsed_str(self) -> str:
        elapsed = int(time.monotonic() - self._start_time)
        h, rem = divmod(elapsed, 3600)
        m, s = divmod(rem, 60)
        if h:
            return f"{h}h {m:02d}m {s:02d}s"
        return f"{m}m {s:02d}s"

    def _build_layout(self) -> Layout:
        layout = Layout()

        layout.split_column(
            Layout(name="header", size=3),
            Layout(name="top", size=12),
            Layout(name="bottom", ratio=1, minimum_size=8),
            Layout(name="footer", size=3),
        )

        # Header
        cycle_str = f"Cycle {self._cycle}/{self._max_cycles}" if self._max_cycles else f"Cycle {self._cycle}"
        header_text = Text.assemble(
            ("  UNTANGLE ", "bold white on blue"),
            (f"  {cycle_str}  ", "bold cyan"),
            (f"  Phase: {self._phase}  ", "bold yellow"),
            (f"  Elapsed: {self._elapsed_str()}  ", "dim"),
        )
        layout["header"].update(Panel(header_text, style="blue"))

        # Top row: plan steps | budget
        layout["top"].split_row(
            Layout(name="plan", ratio=2),
            Layout(name="budget", ratio=1),
        )

        layout["plan"].update(self._build_plan_panel())
        layout["budget"].update(self._build_budget_panel())

        # Bottom row: activity log | current operation
        layout["bottom"].split_row(
            Layout(name="activity", ratio=2),
            Layout(name="current", ratio=1),
        )

        layout["activity"].update(self._build_activity_panel())
        layout["current"].update(self._build_current_panel())

        # Footer
        footer_text = (
            f"  LLM: {self._llm_calls}  |  Tools: {self._tool_calls}  |  "
            f"Decisions: {self._decisions}  |  "
            f"Tokens: {self._total_tokens:,}  |  Cost: ${self._total_cost:.4f}"
        )
        layout["footer"].update(Panel(Text(footer_text, style="dim"), style="dim"))

        return layout

    def _build_plan_panel(self) -> Panel:
        table = Table(show_header=True, header_style="bold", expand=True, padding=(0, 1))
        table.add_column("#", width=3, style="dim")
        table.add_column("Action", style="cyan", ratio=1)
        table.add_column("Target", ratio=2)
        table.add_column("Status", width=10, justify="center")

        status_icons = {
            "completed": "[green]done[/green]",
            "failed": "[red]fail[/red]",
            "running": "[yellow]>>>[/yellow]",
            "pending": "[dim]...[/dim]",
        }

        for step in self._plan_steps[:8]:
            s = step.get("_status", "pending")
            table.add_row(
                str(step.get("order", "?")),
                step.get("action", "?"),
                step.get("target", "?")[:40],
                status_icons.get(s, f"[dim]{s}[/dim]"),
            )

        if len(self._plan_steps) > 8:
            table.add_row("", f"... +{len(self._plan_steps) - 8} more", "", "")

        return Panel(table, title="Plan Steps", border_style="cyan")

    def _build_budget_panel(self) -> Panel:
        lines: list[str] = []

        lines.append(f"Cost: ${self._total_cost:.4f}")
        lines.append(f"Tokens: {self._total_tokens:,}")
        lines.append(f"LLM Calls: {self._llm_calls}")
        lines.append("")
        lines.append(f"Tools: {self._tool_calls}")
        lines.append(f"Decisions: {self._decisions}")

        return Panel("\n".join(lines), title="Budget", border_style="green")

    def _build_activity_panel(self) -> Panel:
        table = Table(show_header=False, expand=True, padding=(0, 1), show_edge=False)
        table.add_column("Time", width=8, style="dim")
        table.add_column("Tag", width=8)
        table.add_column("Message", ratio=1)

        tag_styles = {
            "LLM": "cyan",
            "TOOL": "magenta",
            "DECISION": "green",
            "PHASE": "bold blue",
            "INFO": "dim",
            "WARN": "yellow",
            "ERROR": "red bold",
            "BUDGET": "yellow bold",
            "STEP": "bold",
        }

        for ts, tag, msg in self._activity:
            time_str = ts.strftime("%H:%M:%S")
            style = tag_styles.get(tag, "")
            table.add_row(time_str, f"[{style}]{tag}[/{style}]", msg[:80])

        return Panel(table, title="Activity Log", border_style="yellow")

    def _build_current_panel(self) -> Panel:
        lines: list[str] = []

        if self._current_step:
            lines.append(f"Step: {self._current_step}")
        if self._current_target:
            lines.append(f"Target: {self._current_target}")
        if self._current_retry:
            lines.append(f"Retry: {self._current_retry}")
        if not lines:
            lines.append("[dim]Waiting...[/dim]")

        return Panel("\n".join(lines), title="Current Operation", border_style="magenta")
