"""Rich CLI display components for UNTANGLE.

Provides reusable Rich components for beautiful terminal output.
"""

from typing import Any

from rich.console import Console, Group
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
)
from rich.table import Table
from rich.tree import Tree

console = Console()


def create_progress_panel(
    title: str,
    phases: dict[str, dict[str, Any]],
) -> Panel:
    """Create a progress panel showing phase completion.

    Args:
        title: Panel title
        phases: Dict of phase_name -> {"progress": float, "status": str}

    Returns:
        Rich Panel with progress table
    """
    table = Table(show_header=True, header_style="bold")
    table.add_column("Phase", style="cyan")
    table.add_column("Progress", justify="right")
    table.add_column("Status")

    for phase, info in phases.items():
        progress = info.get("progress", 0.0)
        status = info.get("status", "pending")

        # Progress bar as text
        bar_width = 20
        filled = int(progress * bar_width)
        bar = "█" * filled + "░" * (bar_width - filled)

        # Status styling
        status_style = {
            "complete": "[green]Complete[/green]",
            "in_progress": "[yellow]In Progress[/yellow]",
            "pending": "[dim]Pending[/dim]",
            "failed": "[red]Failed[/red]",
        }.get(status, status)

        table.add_row(
            phase.title(),
            f"{bar} {progress*100:.0f}%",
            status_style,
        )

    return Panel(table, title=title, border_style="blue")


def create_decision_table(decisions: list[dict[str, Any]], limit: int = 10) -> Table:
    """Create a table showing recent decisions.

    Args:
        decisions: List of decision dicts with timestamp, agent, action_type, outcome
        limit: Max rows to show

    Returns:
        Rich Table
    """
    table = Table(
        title="Recent Decisions",
        show_header=True,
        header_style="bold magenta",
    )
    table.add_column("Time", style="dim")
    table.add_column("Agent", style="cyan")
    table.add_column("Action", style="yellow")
    table.add_column("Target")
    table.add_column("Outcome")

    for d in decisions[:limit]:
        # Format timestamp
        ts = d.get("timestamp", "")
        if hasattr(ts, "strftime"):
            ts = ts.strftime("%H:%M:%S")
        elif isinstance(ts, str) and len(ts) > 19:
            ts = ts[11:19]  # Extract time portion

        # Outcome styling
        outcome = d.get("outcome", "pending")
        outcome_styled = {
            "success": "[green]✓ success[/green]",
            "failure": "[red]✗ failure[/red]",
            "rolled_back": "[yellow]↩ rolled back[/yellow]",
            "pending": "[dim]… pending[/dim]",
        }.get(outcome, outcome)

        # Truncate target
        target = str(d.get("target", d.get("description", "")))[:30]
        if len(str(d.get("target", d.get("description", "")))) > 30:
            target += "…"

        table.add_row(
            str(ts),
            d.get("agent", ""),
            d.get("action_type", ""),
            target,
            outcome_styled,
        )

    return table


def create_dependency_tree(
    root_name: str,
    dependencies: dict[str, list[str]],
    max_depth: int = 3,
) -> Tree:
    """Create an ASCII tree visualization of dependencies.

    Args:
        root_name: Name of the root entity
        dependencies: Dict mapping entity names to their dependencies
        max_depth: Maximum depth to display

    Returns:
        Rich Tree
    """
    tree = Tree(f"[bold cyan]{root_name}[/bold cyan]")

    def add_deps(parent: Tree, name: str, depth: int, seen: set[str]) -> None:
        if depth >= max_depth or name in seen:
            return
        seen.add(name)

        deps = dependencies.get(name, [])
        for dep in deps[:10]:  # Limit children
            style = "green" if dep not in seen else "dim"
            child = parent.add(f"[{style}]{dep}[/{style}]")
            add_deps(child, dep, depth + 1, seen)

        if len(deps) > 10:
            parent.add(f"[dim]... +{len(deps) - 10} more[/dim]")

    add_deps(tree, root_name, 0, set())
    return tree


def create_smell_table(smells: list[dict[str, Any]], limit: int = 15) -> Table:
    """Create a table showing code smells.

    Args:
        smells: List of smell dicts with entity_name, smell_type, severity, path
        limit: Max rows to show

    Returns:
        Rich Table
    """
    table = Table(
        title="Code Smells Detected",
        show_header=True,
        header_style="bold red",
    )
    table.add_column("Entity", style="cyan")
    table.add_column("Smell Type", style="yellow")
    table.add_column("Severity")
    table.add_column("Path", style="dim")

    for s in smells[:limit]:
        # Severity styling
        severity = s.get("severity", "medium")
        severity_styled = {
            "high": "[red]HIGH[/red]",
            "medium": "[yellow]MEDIUM[/yellow]",
            "low": "[green]LOW[/green]",
        }.get(severity, severity)

        # Truncate path
        path = s.get("path", "")
        if len(path) > 40:
            path = "…" + path[-39:]

        table.add_row(
            s.get("entity_name", s.get("name", "")),
            s.get("smell_type", s.get("type", "")),
            severity_styled,
            path,
        )

    if len(smells) > limit:
        table.add_row(
            f"[dim]... +{len(smells) - limit} more[/dim]",
            "", "", ""
        )

    return table


def create_plan_table(steps: list[dict[str, Any]]) -> Table:
    """Create a table showing refactoring plan steps.

    Args:
        steps: List of step dicts with order, action, target, status, risk

    Returns:
        Rich Table
    """
    table = Table(
        title="Refactoring Plan",
        show_header=True,
        header_style="bold blue",
    )
    table.add_column("#", style="dim", width=3)
    table.add_column("Action", style="cyan")
    table.add_column("Target")
    table.add_column("Status")
    table.add_column("Risk")

    for step in steps:
        # Status icon
        status = step.get("status", "pending")
        status_styled = {
            "completed": "[green]✓ Done[/green]",
            "in_progress": "[yellow]▶ Running[/yellow]",
            "failed": "[red]✗ Failed[/red]",
            "skipped": "[dim]⊘ Skipped[/dim]",
            "pending": "[dim]○ Pending[/dim]",
        }.get(status, status)

        # Risk styling
        risk = step.get("risk", step.get("estimated_risk", "medium"))
        risk_styled = {
            "high": "[red]●●●[/red]",
            "medium": "[yellow]●●○[/yellow]",
            "low": "[green]●○○[/green]",
        }.get(risk, risk)

        # Truncate target
        target = str(step.get("target", ""))
        if len(target) > 35:
            target = target[:32] + "…"

        table.add_row(
            str(step.get("order", "")),
            step.get("action", ""),
            target,
            status_styled,
            risk_styled,
        )

    return table


def create_budget_panel(budget: dict[str, Any]) -> Panel:
    """Create a panel showing budget usage.

    Args:
        budget: Dict with tokens_used, cost, limit, etc.

    Returns:
        Rich Panel
    """
    used = budget.get("total_cost", budget.get("cost", 0))
    limit = budget.get("limit", 10.0)
    pct = (used / limit * 100) if limit > 0 else 0

    # Color based on usage
    if pct > 90:
        color = "red"
    elif pct > 75:
        color = "yellow"
    else:
        color = "green"

    tokens = budget.get("total_tokens", budget.get("tokens_used", 0))

    content = f"""[{color}]${used:.4f}[/{color}] / ${limit:.2f} ({pct:.1f}%)
Tokens: {tokens:,}"""

    return Panel(content, title="Budget", border_style=color, width=35)


def create_analysis_progress() -> Progress:
    """Create a progress bar for analysis operations.

    Returns:
        Rich Progress context manager
    """
    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        TimeElapsedColumn(),
        console=console,
    )


def display_header(title: str, subtitle: str = "") -> None:
    """Display a styled header.

    Args:
        title: Main title
        subtitle: Optional subtitle
    """
    content = f"[bold white]{title}[/bold white]"
    if subtitle:
        content += f"\n[dim]{subtitle}[/dim]"

    console.print(Panel(content, border_style="blue", padding=(1, 2)))


def display_success(message: str) -> None:
    """Display a success message."""
    console.print(f"[green]✓[/green] {message}")


def display_error(message: str) -> None:
    """Display an error message."""
    console.print(f"[red]✗[/red] {message}")


def display_warning(message: str) -> None:
    """Display a warning message."""
    console.print(f"[yellow]![/yellow] {message}")


def display_info(message: str) -> None:
    """Display an info message."""
    console.print(f"[blue]ℹ[/blue] {message}")
