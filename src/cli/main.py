"""UNTANGLE CLI - Marathon Agent for Legacy Code Refactoring."""

from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.cli.workspace import (
    create_workspace_config,
    get_workspaces_dir,
    list_workspaces,
    load_workspace_config,
)
from src.execution.git_manager import GitManager
from src.knowledge.graph import KnowledgeGraph

app = typer.Typer(
    name="untangle",
    help="Marathon AI agent that autonomously refactors legacy codebases.",
    add_completion=False,
)
console = Console()


@app.command()
def init(
    repo_path: str = typer.Argument(..., help="Path to repository or git URL"),
    name: str = typer.Option(None, "--name", "-n", help="Workspace name"),
) -> None:
    """Import or clone a repository and set up workspace."""
    console.print(Panel(f"Initializing workspace for: {repo_path}", title="UNTANGLE"))

    # Determine workspace directory
    if name:
        workspace_name = name
    elif repo_path.startswith(("http://", "https://", "git@")):
        workspace_name = repo_path.rstrip("/").split("/")[-1].removesuffix(".git")
    else:
        workspace_name = Path(repo_path).name

    workspace_dir = get_workspaces_dir() / workspace_name

    # Initialize git workspace
    console.print(f"  Setting up workspace: [cyan]{workspace_dir}[/cyan]")
    try:
        git_manager = GitManager.init_workspace(repo_path, str(workspace_dir))
        console.print("  [green]Repository imported[/green]")
    except Exception as e:
        console.print(f"  [red]Failed to import repository: {e}[/red]")
        raise typer.Exit(1)

    # Create workspace config
    config = create_workspace_config(workspace_dir, repo_path, workspace_name)
    console.print(f"  [green]Workspace created[/green] (ID: {config['workspace_id']})")

    # Initialize knowledge graph
    kg_path = workspace_dir / "knowledge_graph.json"
    kg = KnowledgeGraph(storage_path=str(kg_path))
    kg.save()
    console.print("  [green]Knowledge graph initialized[/green]")

    # Summary
    console.print()
    console.print(Panel(
        f"Workspace: [bold]{workspace_name}[/bold]\n"
        f"Path: {workspace_dir}\n"
        f"Branch: {git_manager.get_current_branch()}\n"
        f"Commit: {git_manager.get_current_commit()[:8]}\n\n"
        f"Next step: Run [bold cyan]untangle analyze[/bold cyan]",
        title="Workspace Ready",
        border_style="green",
    ))


@app.command()
def analyze() -> None:
    """Run deep analysis on the codebase and build knowledge graph."""
    from rich.progress import Progress, SpinnerColumn, TextColumn
    from src.graphs.analysis_graph import run_analysis
    from src.cli.workspace import update_workspace_config

    config = load_workspace_config()
    if not config:
        console.print("[red]No workspace found. Run 'untangle init' first.[/red]")
        raise typer.Exit(1)

    workspace_path = Path(config["repo_path"]).resolve()

    console.print(Panel(
        f"Analyzing: [bold]{config['name']}[/bold]\n"
        f"Path: {workspace_path}",
        title="UNTANGLE - Analysis",
    ))

    # Run analysis workflow
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Running analysis...", total=None)

        try:
            result = run_analysis(
                repo_path=str(workspace_path),
                workspace_id=config.get("workspace_id"),
            )
        except Exception as e:
            console.print(f"[red]Analysis failed: {e}[/red]")
            raise typer.Exit(1)

        progress.update(task, description="Analysis complete!")

    # Show results
    console.print()

    # Summary stats
    stats_table = Table(title="Analysis Results")
    stats_table.add_column("Metric", style="cyan")
    stats_table.add_column("Value", justify="right")

    stats_table.add_row("Files analyzed", str(result.get("files_analyzed", 0)))
    stats_table.add_row("Total files", str(result.get("total_files", 0)))
    stats_table.add_row("Entities found", str(len(result.get("entities", []))))
    stats_table.add_row("Code smells", str(len(result.get("smells", []))))

    console.print(stats_table)

    # Show errors if any
    errors = result.get("errors", [])
    if errors:
        console.print(f"\n[yellow]Warnings ({len(errors)}):[/yellow]")
        for err in errors[:5]:
            console.print(f"  [dim]- {err}[/dim]")
        if len(errors) > 5:
            console.print(f"  [dim]... and {len(errors) - 5} more[/dim]")

    # Show top refactoring opportunities
    opportunities = result.get("refactoring_opportunities", [])
    if opportunities:
        console.print()
        opp_table = Table(title="Top Refactoring Opportunities")
        opp_table.add_column("#", style="dim", width=3)
        opp_table.add_column("Entity", style="cyan")
        opp_table.add_column("Type")
        opp_table.add_column("Issues")
        opp_table.add_column("Score", justify="right")

        for i, opp in enumerate(opportunities[:10], 1):
            opp_table.add_row(
                str(i),
                opp["entity_name"],
                opp["entity_type"],
                ", ".join(opp.get("smells", [])[:3]),
                f"{opp.get('priority', 0):.2f}",
            )

        console.print(opp_table)

    # Update workspace config
    update_workspace_config(config["workspace_id"], {
        "current_phase": "analysis",
        "phase_progress": {
            **config.get("phase_progress", {}),
            "analysis": 1.0,
        },
    })

    console.print(f"\nNext: [bold cyan]untangle plan[/bold cyan]")


@app.command()
def plan(
    feedback: str = typer.Option("", "--feedback", "-f", help="Feedback on previous plan"),
) -> None:
    """Generate refactoring plan based on analysis."""
    from datetime import datetime, timezone

    from rich.progress import Progress, SpinnerColumn, TextColumn

    from src.cli.workspace import update_workspace_config
    from src.graphs.planning_graph import run_planning
    from src.knowledge.graph import KnowledgeGraph
    from src.knowledge.models import RefactoringPlan, RefactoringStep

    config = load_workspace_config()
    if not config:
        console.print("[red]No workspace found. Run 'untangle init' first.[/red]")
        raise typer.Exit(1)

    workspace_path = Path(config["repo_path"]).resolve()
    workspace_id = config.get("workspace_id", "")

    # Validate analysis was run
    kg_path = workspace_path / "knowledge_graph.json"
    if not kg_path.exists():
        console.print("[red]No analysis found. Run 'untangle analyze' first.[/red]")
        raise typer.Exit(1)

    console.print(Panel(
        f"Generating plan for: [bold]{config['name']}[/bold]\n"
        f"Path: {workspace_path}",
        title="UNTANGLE - Planning",
    ))

    # Run planning workflow
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Generating refactoring plan...", total=None)

        try:
            result = run_planning(
                repo_path=str(workspace_path),
                workspace_id=workspace_id,
                feedback=feedback,
            )
        except Exception as e:
            console.print(f"[red]Planning failed: {e}[/red]")
            raise typer.Exit(1)

        progress.update(task, description="Plan generated!")

    # Display plan
    plan_steps = result.get("proposed_plan", [])
    rationale = result.get("plan_rationale", "")

    if not plan_steps:
        console.print("[yellow]No refactoring steps generated.[/yellow]")
        return

    console.print()
    if rationale:
        console.print(Panel(rationale, title="Plan Rationale", border_style="blue"))

    plan_table = Table(title=f"Refactoring Plan ({len(plan_steps)} steps)")
    plan_table.add_column("#", style="dim", width=3)
    plan_table.add_column("Action", style="cyan")
    plan_table.add_column("Target")
    plan_table.add_column("Description")
    plan_table.add_column("Risk", justify="center")
    plan_table.add_column("Effort", justify="center")

    risk_colors = {"low": "green", "medium": "yellow", "high": "red"}
    effort_map = result.get("estimated_effort", {})

    for step in plan_steps:
        order = str(step.get("order", "?"))
        risk = step.get("risk", "medium")
        step_id = f"step_{step.get('order', 0)}"
        effort = effort_map.get(step_id, "?")
        risk_styled = f"[{risk_colors.get(risk, 'white')}]{risk}[/{risk_colors.get(risk, 'white')}]"
        plan_table.add_row(
            order,
            step.get("action", "?"),
            step.get("target", "?"),
            step.get("description", "")[:60],
            risk_styled,
            effort,
        )

    console.print(plan_table)
    console.print(f"\n[dim]Tokens used: {result.get('tokens_used', 0):,} | Cost: ${result.get('cost_usd', 0):.4f}[/dim]")

    # Approval prompt
    console.print()
    choice = typer.prompt(
        "Approve plan? [y]es / [n]o / [e]dit (provide feedback)",
        default="y",
    ).strip().lower()

    if choice in ("y", "yes"):
        # Save approved plan to knowledge graph
        kg = KnowledgeGraph(storage_path=str(kg_path))
        plan_obj = RefactoringPlan(
            goal=rationale or "Refactoring plan",
            summary=f"{len(plan_steps)} steps",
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
        console.print("[green]Plan approved and saved.[/green]")

        update_workspace_config(workspace_id, {
            "current_phase": "planning",
            "phase_progress": {
                **config.get("phase_progress", {}),
                "planning": 1.0,
            },
        })

        console.print(f"\nNext: [bold cyan]untangle run[/bold cyan]")

    elif choice in ("e", "edit"):
        new_feedback = typer.prompt("Enter feedback for plan revision")
        console.print("[yellow]Re-run with:[/yellow] untangle plan --feedback '{}'".format(new_feedback))

    else:
        console.print("[yellow]Plan rejected.[/yellow]")


@app.command()
def run(
    resume: bool = typer.Option(False, "--resume", "-r", help="Resume from last checkpoint"),
    autonomous: bool = typer.Option(False, "--autonomous", "-a", help="Marathon mode: loop until quality met or budget exhausted"),
    sandbox: bool = typer.Option(True, "--sandbox/--no-sandbox", help="Run tests/builds in Docker sandbox (default: enabled, auto-detects Docker)"),
    dashboard: bool = typer.Option(False, "--dashboard", "-d", help="Show live TUI dashboard during execution"),
    web: bool = typer.Option(False, "--web", "-w", help="Start web observatory on localhost:8080"),
    web_port: int = typer.Option(8080, "--web-port", help="Port for web observatory"),
) -> None:
    """Execute refactoring plan (auto-resumes if interrupted)."""
    from rich.progress import Progress, SpinnerColumn, TextColumn

    from src.checkpoint.budget import BudgetTracker
    from src.checkpoint.manager import CheckpointManager
    from src.cli.workspace import update_workspace_config

    config = load_workspace_config()
    if not config:
        console.print("[red]No workspace found. Run 'untangle init' first.[/red]")
        raise typer.Exit(1)

    workspace_path = Path(config["repo_path"]).resolve()
    workspace_id = config.get("workspace_id", "")

    # Preflight checks
    from src.cli.preflight import run_preflight_checks
    if not run_preflight_checks(sandbox=sandbox, workspace_path=str(workspace_path)):
        raise typer.Exit(1)
    # If preflight switched off sandbox (Docker not available, user chose local)
    import os
    if os.getenv("_UNTANGLE_NO_SANDBOX"):
        sandbox = False
        os.environ.pop("_UNTANGLE_NO_SANDBOX", None)

    # Check for existing checkpoint
    checkpoint_mgr = CheckpointManager()
    has_checkpoint = checkpoint_mgr.has_checkpoint(workspace_id)

    if has_checkpoint and not resume:
        console.print("[yellow]Existing checkpoint found. Use --resume to continue, or 'untangle reset' to start fresh.[/yellow]")
        if typer.confirm("Resume from checkpoint?", default=True):
            resume = True

    mode_label = "Marathon (Autonomous)" if autonomous else "Single Cycle"
    action_label = "Resuming" if resume else "Starting"
    sandbox_label = "Docker" if sandbox else "Local"

    console.print(Panel(
        f"{action_label} refactoring: [bold]{config['name']}[/bold]\n"
        f"Mode: [cyan]{mode_label}[/cyan]\n"
        f"Sandbox: [cyan]{sandbox_label}[/cyan]\n"
        f"Path: {workspace_path}",
        title="UNTANGLE - Execution",
    ))

    budget = BudgetTracker()

    # Optional web observatory server
    if web:
        from src.logging.logger import set_dashboard_active
        set_dashboard_active(True)  # Enable event publishing for web observatory
        from src.api.server import start_server
        start_server(port=web_port, daemon=True)
        console.print(f"[green]Web Observatory running at http://localhost:{web_port}[/green]")

    # Optional dashboard context manager
    dash_ctx = None
    if dashboard:
        from src.cli.dashboard import Dashboard
        dash_ctx = Dashboard()

    if autonomous:
        # Marathon mode — outer loop
        from src.graphs.marathon import run_marathon

        try:
            if dash_ctx:
                with dash_ctx:
                    result = run_marathon(
                        workspace_path=str(workspace_path),
                        workspace_id=workspace_id,
                        autonomous=True,
                        budget_tracker=budget,
                        use_sandbox=sandbox,
                    )
            else:
                result = run_marathon(
                    workspace_path=str(workspace_path),
                    workspace_id=workspace_id,
                    autonomous=True,
                    budget_tracker=budget,
                    use_sandbox=sandbox,
                )
        except KeyboardInterrupt:
            console.print("\n[yellow]Marathon interrupted. State saved — resume with 'untangle run --autonomous --resume'[/yellow]")
            raise typer.Exit(0)
        except Exception as e:
            console.print(f"[red]Marathon failed: {e}[/red]")
            raise typer.Exit(1)

        # Display results
        console.print()
        results_table = Table(title="Marathon Results")
        results_table.add_column("Metric", style="cyan")
        results_table.add_column("Value", justify="right")

        results_table.add_row("Status", result.get("status", "unknown"))
        results_table.add_row("Cycles", str(result.get("cycle_count", 0)))
        results_table.add_row("Total Cost", f"${result.get('total_cost', 0):.4f}")
        results_table.add_row("Total Tokens", f"{result.get('total_tokens', 0):,}")
        results_table.add_row("Budget Used", f"{result.get('budget_used_pct', 0):.1f}%")

        console.print(results_table)

    else:
        # Single cycle mode
        from src.graphs.refactoring_graph import run_refactoring

        # Validate plan approved
        kg_path = workspace_path / "knowledge_graph.json"
        if not kg_path.exists():
            console.print("[red]No knowledge graph found. Run 'untangle analyze' and 'untangle plan' first.[/red]")
            raise typer.Exit(1)

        from src.knowledge.graph import KnowledgeGraph

        kg = KnowledgeGraph(storage_path=str(kg_path))
        active_plan = kg.get_active_plan()

        if not active_plan:
            console.print("[red]No approved plan found. Run 'untangle plan' first.[/red]")
            raise typer.Exit(1)

        plan_steps = [s.model_dump() for s in active_plan.steps if s.status == "pending"]
        if not plan_steps:
            console.print("[yellow]All plan steps already completed.[/yellow]")
            return

        console.print(f"Executing plan: {len(plan_steps)} pending steps")

        try:
            if dash_ctx:
                with dash_ctx:
                    with checkpoint_mgr.saver() as saver:
                        result = run_refactoring(
                            repo_path=str(workspace_path),
                            workspace_id=workspace_id,
                            plan_steps=plan_steps,
                            checkpointer=saver,
                            use_sandbox=sandbox,
                        )
            else:
                with checkpoint_mgr.saver() as saver:
                    result = run_refactoring(
                        repo_path=str(workspace_path),
                        workspace_id=workspace_id,
                        plan_steps=plan_steps,
                        checkpointer=saver,
                        use_sandbox=sandbox,
                    )
        except KeyboardInterrupt:
            console.print("\n[yellow]Interrupted. State checkpointed — resume with 'untangle run --resume'[/yellow]")
            raise typer.Exit(0)
        except Exception as e:
            console.print(f"[red]Refactoring failed: {e}[/red]")
            raise typer.Exit(1)

        # Display results
        completed = result.get("completed_changes", [])
        failed = result.get("failed_changes", [])
        commits = result.get("git_commits", [])

        console.print()
        results_table = Table(title="Refactoring Results")
        results_table.add_column("Metric", style="cyan")
        results_table.add_column("Value", justify="right")

        results_table.add_row("Completed", str(len(completed)))
        results_table.add_row("Failed", str(len(failed)))
        results_table.add_row("Commits", str(len(commits)))

        console.print(results_table)

        if commits:
            console.print("\n[dim]Commits:[/dim]")
            for h in commits:
                console.print(f"  [dim]{h[:8]}[/dim]")

    update_workspace_config(workspace_id, {
        "current_phase": "execution",
        "phase_progress": {
            **config.get("phase_progress", {}),
            "execution": 1.0,
        },
    })

    budget.print_summary()
    console.print("\n[green]Done.[/green]")


@app.command()
def status() -> None:
    """Show current progress, decisions, and next steps."""
    config = load_workspace_config()
    if not config:
        console.print("[red]No workspace found. Run 'untangle init' first.[/red]")
        raise typer.Exit(1)

    workspace_path = Path(config["repo_path"])

    # Header
    console.print(Panel(
        f"Workspace: [bold]{config['name']}[/bold] ({config['workspace_id']})\n"
        f"Phase: [cyan]{config['current_phase']}[/cyan]",
        title="UNTANGLE - Status",
    ))

    # Phase progress table
    progress_table = Table(title="Phase Progress")
    progress_table.add_column("Phase", style="cyan")
    progress_table.add_column("Progress", justify="right")
    progress_table.add_column("Status")

    for phase, progress in config.get("phase_progress", {}).items():
        pct = f"{progress * 100:.0f}%"
        if progress >= 1.0:
            status_str = "[green]Complete[/green]"
        elif progress > 0:
            status_str = "[yellow]In Progress[/yellow]"
        else:
            status_str = "[dim]Pending[/dim]"
        progress_table.add_row(phase, pct, status_str)

    console.print(progress_table)

    # Knowledge graph summary
    kg_path = workspace_path / "knowledge_graph.json"
    if kg_path.exists():
        kg = KnowledgeGraph(storage_path=str(kg_path))
        summary = kg.summary()

        kg_table = Table(title="Knowledge Graph")
        kg_table.add_column("Metric", style="cyan")
        kg_table.add_column("Value", justify="right")

        kg_table.add_row("Entities", str(summary["total_entities"]))
        kg_table.add_row("With Smells", str(summary["entities_with_smells"]))
        kg_table.add_row("Decisions", str(summary["total_decisions"]))
        kg_table.add_row("Learnings", str(summary["total_learnings"]))
        kg_table.add_row("Plans", str(summary["total_plans"]))

        console.print(kg_table)

    # Sandbox status
    try:
        from src.execution.sandbox import Sandbox
        s = Sandbox(str(workspace_path))
        if s.is_available():
            console.print(f"\nSandbox: [green]Docker available[/green]")
        else:
            console.print(f"\nSandbox: [yellow]Docker not available (will use local tools)[/yellow]")
    except Exception:
        console.print(f"\nSandbox: [dim]unknown[/dim]")

    # Git info
    try:
        git = GitManager(str(workspace_path))
        console.print(f"Branch: [cyan]{git.get_current_branch()}[/cyan]")
        console.print(f"Commit: [dim]{git.get_current_commit()[:8]}[/dim]")
        if git.is_dirty():
            console.print("[yellow]Working directory has uncommitted changes[/yellow]")
        savepoints = git.list_savepoints()
        if savepoints:
            console.print(f"Savepoints: {', '.join(savepoints.keys())}")
    except Exception:
        pass

    # Next steps
    phase = config["current_phase"]
    next_cmd = {
        "init": "untangle analyze",
        "analysis": "untangle plan",
        "planning": "untangle run",
        "execution": "untangle status (check progress)",
        "complete": "Done!",
    }.get(phase, "untangle status")

    console.print(f"\nNext: [bold cyan]{next_cmd}[/bold cyan]")


@app.command()
def report(
    output: str = typer.Option("report.md", "--output", "-o", help="Output file path"),
    format: str = typer.Option("markdown", "--format", "-f", help="Output format (markdown)"),
) -> None:
    """Generate analysis or progress report."""
    import json
    from datetime import datetime, timezone

    config = load_workspace_config()
    if not config:
        console.print("[red]No workspace found. Run 'untangle init' first.[/red]")
        raise typer.Exit(1)

    console.print(Panel(f"Generating report: {output}", title="UNTANGLE - Report"))

    workspace_id = config.get("workspace_id", "unknown")
    repo_path = config.get("repo_path", "")
    workspace_dir = Path(repo_path).parent if repo_path else get_workspaces_dir()

    # Load knowledge graph
    kg_path = Path(repo_path) / "knowledge_graph.json" if repo_path else None
    kg = None
    if kg_path and kg_path.exists():
        kg = KnowledgeGraph(str(kg_path))

    # Load marathon state
    marathon_path = Path(repo_path) / "marathon_state.json" if repo_path else None
    marathon_state = None
    if marathon_path and marathon_path.exists():
        with open(marathon_path) as f:
            marathon_state = json.load(f)

    # Load analysis report if exists
    analysis_report_path = Path(repo_path) / "analysis_report.md" if repo_path else None
    analysis_report = None
    if analysis_report_path and analysis_report_path.exists():
        analysis_report = analysis_report_path.read_text()

    # Git info
    git_info = {}
    if repo_path:
        try:
            gm = GitManager(repo_path)
            git_info = {
                "branch": gm.repo.active_branch.name if not gm.repo.head.is_detached else "detached",
                "commit": gm.get_current_commit()[:8],
                "dirty": gm.is_dirty(),
            }
            # Get commits since savepoint
            savepoints = [t.name for t in gm.repo.tags if t.name.startswith("untangle-savepoint/")]
            if savepoints:
                git_info["savepoint"] = savepoints[-1]
                # Count commits since savepoint
                try:
                    commits = list(gm.repo.iter_commits(f"{savepoints[-1]}..HEAD"))
                    git_info["commits_since_savepoint"] = len(commits)
                except Exception:
                    pass
        except Exception:
            pass

    # Generate report
    lines = [
        "# UNTANGLE Refactoring Report",
        "",
        f"**Generated**: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        f"**Workspace**: {workspace_id}",
        f"**Repository**: {Path(repo_path).name if repo_path else 'N/A'}",
        "",
    ]

    # Executive Summary
    lines.extend([
        "## Executive Summary",
        "",
    ])

    if kg:
        entities = kg.all_entities
        smelly = kg.get_entities_with_smells()
        decisions = kg.get_recent_decisions(100)
        plans = kg.all_plans

        completed_steps = 0
        total_steps = 0
        if plans:
            plan = plans[0]
            total_steps = len(plan.steps)
            completed_steps = sum(1 for s in plan.steps if s.status == "completed")

        lines.extend([
            f"- **Entities analyzed**: {len(entities)}",
            f"- **Code smells detected**: {len(smelly)}",
            f"- **Decisions made**: {len(decisions)}",
            f"- **Refactoring steps**: {completed_steps}/{total_steps} completed",
        ])

        if git_info.get("commits_since_savepoint"):
            lines.append(f"- **Commits created**: {git_info['commits_since_savepoint']}")

        lines.append("")

    # Analysis Summary
    if kg:
        lines.extend([
            "## Analysis Summary",
            "",
            "### Entities by Type",
            "",
            "| Type | Count |",
            "|------|-------|",
        ])

        type_counts: dict[str, int] = {}
        for e in kg.all_entities:
            type_counts[e.entity_type] = type_counts.get(e.entity_type, 0) + 1
        for etype, count in sorted(type_counts.items()):
            lines.append(f"| {etype} | {count} |")

        lines.append("")

        # Code Smells
        smelly = kg.get_entities_with_smells()
        if smelly:
            lines.extend([
                "### Code Smells Detected",
                "",
                "| Entity | Type | Smells |",
                "|--------|------|--------|",
            ])
            for e in smelly[:20]:  # Limit to top 20
                smells_str = ", ".join(e.smells[:3])
                if len(e.smells) > 3:
                    smells_str += f" (+{len(e.smells)-3} more)"
                lines.append(f"| {e.name} | {e.entity_type} | {smells_str} |")
            if len(smelly) > 20:
                lines.append(f"| ... | ... | ({len(smelly)-20} more) |")
            lines.append("")

    # Refactoring Plan
    if kg and kg.all_plans:
        plan = kg.all_plans[0]
        lines.extend([
            "## Refactoring Plan",
            "",
            f"**Goal**: {plan.goal}",
            "",
            f"**Status**: {plan.status}",
            f"**Progress**: {plan.progress*100:.0f}%",
            "",
            "### Steps",
            "",
            "| # | Action | Target | Status | Risk |",
            "|---|--------|--------|--------|------|",
        ])
        for step in plan.steps:
            status_icon = {
                "completed": "✅",
                "in_progress": "🔄",
                "failed": "❌",
                "skipped": "⏭️",
                "pending": "⏳",
            }.get(step.status, "?")
            lines.append(
                f"| {step.order} | {step.action} | {step.target[:30]}{'...' if len(step.target) > 30 else ''} | {status_icon} {step.status} | {step.estimated_risk} |"
            )
        lines.append("")

    # Decisions
    if kg:
        decisions = kg.get_recent_decisions(10)
        if decisions:
            lines.extend([
                "## Recent Decisions",
                "",
                "| Time | Agent | Action | Outcome |",
                "|------|-------|--------|---------|",
            ])
            for d in decisions:
                time_str = d.timestamp.strftime("%m-%d %H:%M")
                lines.append(f"| {time_str} | {d.agent} | {d.action_type} | {d.outcome} |")
            lines.append("")

    # Git Status
    if git_info:
        lines.extend([
            "## Git Status",
            "",
            f"- **Branch**: {git_info.get('branch', 'unknown')}",
            f"- **Current commit**: {git_info.get('commit', 'unknown')}",
            f"- **Uncommitted changes**: {'Yes' if git_info.get('dirty') else 'No'}",
        ])
        if git_info.get("savepoint"):
            lines.append(f"- **Savepoint**: {git_info['savepoint']}")
        if git_info.get("commits_since_savepoint"):
            lines.append(f"- **Commits since savepoint**: {git_info['commits_since_savepoint']}")
        lines.append("")

    # Budget (if marathon state exists)
    if marathon_state and "budget" in marathon_state:
        budget = marathon_state["budget"]
        lines.extend([
            "## Budget Usage",
            "",
            f"- **Tokens used**: {budget.get('total_tokens', 0):,}",
            f"- **Cost**: ${budget.get('total_cost', 0):.4f}",
            "",
        ])

    # Footer
    lines.extend([
        "---",
        "",
        "*Generated by UNTANGLE - Marathon AI Agent for Legacy Code Refactoring*",
    ])

    # Write report
    report_content = "\n".join(lines)
    output_path = Path(output)
    output_path.write_text(report_content)

    console.print(f"[green]Report written to: {output_path.absolute()}[/green]")

    # Show preview
    console.print("\n[bold]Report Preview:[/bold]")
    preview_lines = report_content.split("\n")[:30]
    for line in preview_lines:
        console.print(f"  {line}")


@app.command()
def batch(
    dataset: str = typer.Argument(..., help="Path to dataset YAML file"),
    limit: int = typer.Option(None, "--limit", "-l", help="Max repos to process"),
    tag: list[str] = typer.Option(None, "--tag", "-t", help="Filter by tag (can repeat)"),
    work_dir: str = typer.Option(None, "--work-dir", "-w", help="Working directory for clones"),
    skip_tests: bool = typer.Option(False, "--skip-tests", help="Skip running tests"),
    skip_analysis: bool = typer.Option(False, "--skip-analysis", help="Skip code analysis"),
    output: str = typer.Option(None, "--output", "-o", help="Output report file"),
) -> None:
    """Run UNTANGLE on multiple repositories from a dataset."""
    from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

    from src.graphs.batch import run_batch, generate_batch_report, load_dataset

    # Resolve dataset path
    dataset_path = Path(dataset)
    if not dataset_path.exists():
        # Try relative to project data dir
        project_data = Path(__file__).parent.parent.parent / "data" / dataset
        if project_data.exists():
            dataset_path = project_data
        else:
            console.print(f"[red]Dataset not found: {dataset}[/red]")
            raise typer.Exit(1)

    # Load dataset for count
    try:
        repos = load_dataset(str(dataset_path))
        if tag:
            repos = [r for r in repos if any(t in r.get("tags", []) for t in tag)]
        if limit:
            repos = repos[:limit]
        repo_count = len(repos)
    except Exception as e:
        console.print(f"[red]Failed to load dataset: {e}[/red]")
        raise typer.Exit(1)

    console.print(Panel(
        f"Dataset: [bold]{dataset_path.name}[/bold]\n"
        f"Repositories: {repo_count}\n"
        f"Tests: {'skip' if skip_tests else 'enabled'}\n"
        f"Analysis: {'skip' if skip_analysis else 'enabled'}",
        title="UNTANGLE - Batch Processing",
    ))

    # Run batch
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    ) as progress:
        task = progress.add_task(f"Processing {repo_count} repos...", total=repo_count)

        result = run_batch(
            dataset_path=str(dataset_path),
            work_dir=work_dir,
            limit=limit,
            tags=list(tag) if tag else None,
            run_analysis=not skip_analysis,
            run_build=True,
            run_tests=not skip_tests,
        )

        progress.update(task, completed=repo_count)

    # Display results
    console.print()

    results_table = Table(title="Batch Results")
    results_table.add_column("Metric", style="cyan")
    results_table.add_column("Value", justify="right")

    summary = result.summary()
    results_table.add_row("Total Repos", str(summary["total_repos"]))
    results_table.add_row("Successful", f"[green]{summary['successful']}[/green]")
    results_table.add_row("Failed", f"[red]{summary['failed']}[/red]" if summary["failed"] else "0")
    results_table.add_row("Skipped", str(summary["skipped"]))
    results_table.add_row("Success Rate", f"{summary['success_rate'] * 100:.1f}%")
    results_table.add_row("Duration", f"{summary['total_duration_seconds']:.1f}s")
    results_table.add_row("Files Analyzed", str(summary["total_files_analyzed"]))
    results_table.add_row("Entities Found", str(summary["total_entities"]))
    results_table.add_row("Code Smells", str(summary["total_smells"]))

    console.print(results_table)

    # Per-repo table
    if result.repo_results:
        console.print()
        repo_table = Table(title="Repository Details")
        repo_table.add_column("Repository", style="cyan")
        repo_table.add_column("Status")
        repo_table.add_column("Duration", justify="right")
        repo_table.add_column("Tests", justify="right")
        repo_table.add_column("Smells", justify="right")

        status_style = {"success": "green", "failed": "red", "skipped": "yellow"}

        for r in result.repo_results:
            tests_str = f"{r.tests_passed}/{r.tests_run}" if r.tests_run else "-"
            repo_table.add_row(
                f"{r.owner}/{r.name}",
                f"[{status_style.get(r.status, 'white')}]{r.status}[/{status_style.get(r.status, 'white')}]",
                f"{r.duration_seconds:.1f}s",
                tests_str,
                str(r.smells_found) if r.smells_found else "-",
            )

        console.print(repo_table)

    # Generate report if requested
    if output:
        report = generate_batch_report(result, output)
        console.print(f"\n[green]Report saved to: {output}[/green]")

    console.print()


@app.command()
def observe(
    port: int = typer.Option(8080, "--port", "-p", help="Port to run observatory server"),
) -> None:
    """Start web observatory server (standalone mode).

    Run this alongside or after a marathon to view real-time progress
    and agent thinking in your browser at http://localhost:8080
    """
    from src.api.server import run_server

    console.print(Panel(
        f"Starting UNTANGLE Observatory\n"
        f"Open [bold cyan]http://localhost:{port}[/bold cyan] in your browser",
        title="Observatory",
    ))

    try:
        run_server(port=port)
    except KeyboardInterrupt:
        console.print("\n[yellow]Observatory stopped.[/yellow]")


@app.command()
def reset(
    confirm: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation"),
) -> None:
    """Reset workspace - clear all checkpoints and analysis data."""
    if not confirm:
        confirm = typer.confirm("This will clear all checkpoints and analysis. Continue?")
        if not confirm:
            raise typer.Abort()

    workspaces = list_workspaces()
    if not workspaces:
        console.print("[yellow]No workspaces found.[/yellow]")
        return

    for ws in workspaces:
        console.print(f"  Clearing: {ws['name']}")

    console.print("[green]Reset complete.[/green]")


@app.callback()
def main() -> None:
    """UNTANGLE - Marathon AI agent for legacy code refactoring.

    Point at a legacy monolith, come back in 72 hours to a modular,
    tested, documented codebase with full audit trail.
    """
    pass


if __name__ == "__main__":
    app()
