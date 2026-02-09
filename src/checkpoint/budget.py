"""Budget tracking for UNTANGLE LLM usage."""

import os
from dataclasses import dataclass, field
from typing import Any

from rich.console import Console
from rich.table import Table

console = Console()

# Gemini pricing (per 1M tokens)
GEMINI_PRICING = {
    "gemini-3-pro-preview": {"input_per_1m": 2.00, "output_per_1m": 12.00},
    "gemini-2.0-flash": {"input_per_1m": 0.10, "output_per_1m": 0.40},
}


@dataclass
class BudgetTracker:
    """Tracks token usage and costs against a budget."""

    max_tokens: int = int(os.getenv("MAX_TOKENS", "1000000000"))
    max_cost_usd: float = float(os.getenv("MAX_COST_USD", "100.0"))

    # Running totals
    total_tokens_in: int = 0
    total_tokens_out: int = 0
    total_cost_usd: float = 0.0
    call_count: int = 0

    # Per-agent breakdown
    agent_usage: dict[str, dict[str, Any]] = field(default_factory=dict)

    # Alert thresholds already triggered
    _alerts_fired: set[int] = field(default_factory=set)

    @property
    def total_tokens(self) -> int:
        return self.total_tokens_in + self.total_tokens_out

    @property
    def tokens_remaining(self) -> int:
        return max(0, self.max_tokens - self.total_tokens)

    @property
    def cost_remaining(self) -> float:
        return max(0.0, self.max_cost_usd - self.total_cost_usd)

    @property
    def token_usage_pct(self) -> float:
        if self.max_tokens == 0:
            return 100.0
        return (self.total_tokens / self.max_tokens) * 100

    @property
    def cost_usage_pct(self) -> float:
        if self.max_cost_usd == 0:
            return 100.0
        return (self.total_cost_usd / self.max_cost_usd) * 100

    def estimate_cost(
        self,
        tokens_in: int,
        tokens_out: int,
        model: str = "gemini-3-pro-preview",
    ) -> float:
        """Estimate the cost of an LLM call."""
        pricing = GEMINI_PRICING.get(model, GEMINI_PRICING["gemini-3-pro-preview"])
        cost_in = (tokens_in / 1_000_000) * pricing["input_per_1m"]
        cost_out = (tokens_out / 1_000_000) * pricing["output_per_1m"]
        return cost_in + cost_out

    def can_afford(self, estimated_tokens: int = 0, estimated_cost: float = 0.0) -> bool:
        """Check if the budget allows for the estimated usage."""
        if self.total_tokens + estimated_tokens > self.max_tokens:
            return False
        if self.total_cost_usd + estimated_cost > self.max_cost_usd:
            return False
        return True

    def record_usage(
        self,
        tokens_in: int,
        tokens_out: int,
        cost: float,
        agent: str = "unknown",
        model: str = "gemini-3-pro-preview",
    ) -> None:
        """Record token usage from an LLM call."""
        self.total_tokens_in += tokens_in
        self.total_tokens_out += tokens_out
        self.total_cost_usd += cost
        self.call_count += 1

        # Track per-agent
        if agent not in self.agent_usage:
            self.agent_usage[agent] = {
                "tokens_in": 0,
                "tokens_out": 0,
                "cost": 0.0,
                "calls": 0,
            }
        self.agent_usage[agent]["tokens_in"] += tokens_in
        self.agent_usage[agent]["tokens_out"] += tokens_out
        self.agent_usage[agent]["cost"] += cost
        self.agent_usage[agent]["calls"] += 1

        # Check alert thresholds
        self._check_alerts()

    def _check_alerts(self) -> None:
        """Fire budget alerts at 50%, 75%, 90% thresholds."""
        from src.logging.logger import _dashboard_active
        for threshold in (50, 75, 90):
            if threshold in self._alerts_fired:
                continue
            if self.cost_usage_pct >= threshold or self.token_usage_pct >= threshold:
                self._alerts_fired.add(threshold)
                if not _dashboard_active:
                    console.print(
                        f"\n[yellow bold]BUDGET ALERT: {threshold}% used[/yellow bold] "
                        f"(${self.total_cost_usd:.2f}/${self.max_cost_usd:.2f}, "
                        f"{self.total_tokens:,}/{self.max_tokens:,} tokens)\n"
                    )
                # Publish budget alert event
                try:
                    from src.cli.events import DashboardEvent, EventBus, EventType
                    bus = EventBus()
                    if bus.has_subscribers:
                        bus.publish(DashboardEvent(
                            type=EventType.BUDGET_ALERT,
                            data={"threshold": threshold, "cost_pct": self.cost_usage_pct, "token_pct": self.token_usage_pct},
                        ))
                except Exception:
                    pass

    def print_summary(self) -> None:
        """Print a Rich table summarizing budget usage."""
        from src.logging.logger import _dashboard_active
        if _dashboard_active:
            return  # Dashboard renders budget info in its own panel
        table = Table(title="Budget Summary")
        table.add_column("Metric", style="cyan")
        table.add_column("Used", justify="right")
        table.add_column("Limit", justify="right")
        table.add_column("Remaining", justify="right")

        table.add_row(
            "Cost",
            f"${self.total_cost_usd:.4f}",
            f"${self.max_cost_usd:.2f}",
            f"${self.cost_remaining:.2f}",
        )
        table.add_row(
            "Tokens",
            f"{self.total_tokens:,}",
            f"{self.max_tokens:,}",
            f"{self.tokens_remaining:,}",
        )
        table.add_row("LLM Calls", str(self.call_count), "-", "-")

        console.print(table)

        if self.agent_usage:
            agent_table = Table(title="Usage by Agent")
            agent_table.add_column("Agent", style="cyan")
            agent_table.add_column("Calls", justify="right")
            agent_table.add_column("Tokens In", justify="right")
            agent_table.add_column("Tokens Out", justify="right")
            agent_table.add_column("Cost", justify="right")

            for agent, usage in sorted(self.agent_usage.items()):
                agent_table.add_row(
                    agent,
                    str(usage["calls"]),
                    f"{usage['tokens_in']:,}",
                    f"{usage['tokens_out']:,}",
                    f"${usage['cost']:.4f}",
                )

            console.print(agent_table)

    def to_dict(self) -> dict[str, Any]:
        """Serialize for checkpoint storage."""
        return {
            "max_tokens": self.max_tokens,
            "max_cost_usd": self.max_cost_usd,
            "total_tokens_in": self.total_tokens_in,
            "total_tokens_out": self.total_tokens_out,
            "total_cost_usd": self.total_cost_usd,
            "call_count": self.call_count,
            "agent_usage": self.agent_usage,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BudgetTracker":
        """Restore from checkpoint data."""
        tracker = cls(
            max_tokens=data.get("max_tokens", 1_000_000_000),
            max_cost_usd=data.get("max_cost_usd", 100.0),
        )
        tracker.total_tokens_in = data.get("total_tokens_in", 0)
        tracker.total_tokens_out = data.get("total_tokens_out", 0)
        tracker.total_cost_usd = data.get("total_cost_usd", 0.0)
        tracker.call_count = data.get("call_count", 0)
        tracker.agent_usage = data.get("agent_usage", {})
        return tracker
