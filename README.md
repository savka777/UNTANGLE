<p align="center">
  <a href="https://ai.google.dev/"><img src="https://img.shields.io/badge/Google_Gemini-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=white" alt="Google Gemini"></a>
  <a href="https://langchain-ai.github.io/langgraph/"><img src="https://img.shields.io/badge/LangGraph-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white" alt="LangGraph"></a>
  <a href="https://www.docker.com/"><img src="https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python_3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+"></a>
</p>

<p align="center">
  <a href="https://github.com/blacknand/m-agent/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-green.svg" alt="License: MIT"></a>
  <a href="https://github.com/astral-sh/ruff"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json" alt="Ruff"></a>
  <a href="https://github.com/blacknand/m-agent"><img src="https://img.shields.io/badge/status-beta-orange" alt="Status: Beta"></a>
</p>

<pre align="center">
██╗   ██╗███╗   ██╗████████╗ █████╗ ███╗   ██╗ ██████╗ ██╗     ███████╗
██║   ██║████╗  ██║╚══██╔══╝██╔══██╗████╗  ██║██╔════╝ ██║     ██╔════╝
██║   ██║██╔██╗ ██║   ██║   ███████║██╔██╗ ██║██║  ███╗██║     █████╗
██║   ██║██║╚██╗██║   ██║   ██╔══██║██║╚██╗██║██║   ██║██║     ██╔══╝
╚██████╔╝██║ ╚████║   ██║   ██║  ██║██║ ╚████║╚██████╔╝███████╗███████╗
 ╚═════╝ ╚═╝  ╚═══╝   ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═══╝ ╚═════╝ ╚══════╝╚══════╝
</pre>

<h3 align="center">Marathon AI Agent for Autonomous Legacy Code Refactoring</h3>

<p align="center">
  <strong>Set it. Forget it. Wake up to cleaner code.</strong>
</p>

<p align="center">
  <img src="docs/assets/dashboard.png" alt="UNTANGLE Dashboard" width="700">
</p>

<p align="center">
  <em>UNTANGLE is an autonomous AI agent that refactors legacy codebases over extended periods—hours to days—without human intervention.</em>
</p>

<p align="center">
  <a href="#quick-start">Quick Start</a> •
  <a href="#how-it-works">How It Works</a> •
  <a href="#web-observatory-dashboard">Dashboard</a> •
  <a href="#cli-reference">CLI Reference</a> •
  <a href="#roadmap">Roadmap</a>
</p>

---

## Features

- **Fully Autonomous** — Runs overnight, wakes you up with cleaner code
- **Test-Verified** — Every change validated against your test suite
- **Git-Safe** — Atomic commits, savepoints, auto-rollback on failure
- **Persistent Memory** — Knowledge graph remembers decisions across sessions
- **Real-time Observatory** — Web dashboard to watch the AI think
- **Sandboxed Execution** — Docker isolation with auto-infrastructure provisioning
- **Research-Capable** — Web search when the agent gets stuck

---

## The Problem: Technical Debt is Eating the World

<table>
<tr>
<td width="50%">

### The $2.41 Trillion Crisis

| Metric | Impact |
|--------|--------|
| **$2.41T** | Annual US technical debt cost (2025) |
| **$3.61M** | Average enterprise technical debt |
| **42%** | Developer time spent on tech debt |
| **25-50%** | Slower feature delivery vs competitors |

</td>
<td width="50%">

### Developer Productivity Drain

| Time Lost | Cost |
|-----------|------|
| **13.5 hrs/week** | Dealing with technical debt |
| **3.8 hrs/week** | Working around bad code |
| **2-5 days/month** | Engineers spend on tech debt |
| **$360K/year** | Wasted for team of 10 devs |

</td>
</tr>
</table>

<details>
<summary><strong>View Full Market Research</strong></summary>

### Annual Technical Debt Costs
- **$2.41 trillion** - US technical debt cost annually (2025) — *Netguru*
- **$1.52 trillion** - US technical debt cost (2022 CISQ report) — *Full Scale*
- **$85 billion** - Worldwide annual opportunity cost from developers dealing with technical debt — *Stripe Developer Coefficient*

### Per-Organization Costs
- **$3.61 million** - Average enterprise technical debt — *CISQ 2022*
- **$3.61 per line of code** - Average technical debt cost — *Unqork*
- **$3 billion annually** - Legacy system maintenance costs (major bank example) — *Devico*

### Refactoring Project Costs
- **$250K - $600K** - Medium-sized enterprise legacy modernization — *Octal Software*
- **$300K - $500K+** - Full system rebuild — *Binmile*
- **$1+ billion** - Large-scale enterprise modernization projects — *Devico*
- **30-40% cost increase** - For complex systems with custom code — *Binmile*

### The AI Opportunity
- **$6.7B → $25.7B** - AI code tools market by 2030 (25.2% CAGR) — *Research and Markets*
- **$1.82B → $14.17B** - Legacy code modernization AI market by 2033 — *DataIntelo*
- **60-80%** - Reduction in technical debt with AI-driven refactoring — *CreateQ*
- **40%** - Improvement in code maintainability metrics — *CreateQ*

</details>

---

## What Makes UNTANGLE Different

| Traditional Refactoring | UNTANGLE |
|------------------------|----------|
| Manual, error-prone | Fully autonomous |
| Hours of developer time | Runs overnight |
| One file at a time | Holistic codebase understanding |
| No verification | Test-verified changes |
| Hope it works | Git savepoints + auto-rollback |
| Lost context between sessions | Persistent knowledge graph |

---

## How It Works

### Marathon Loop

The outer orchestrator runs autonomous cycles until quality thresholds are met or budget is exhausted:

<p align="center">
  <img src="docs/assets/marathon-loop.png" alt="Marathon Loop" width="700">
</p>

### Analysis Pipeline

Deep static analysis builds the knowledge graph:

<p align="center">
  <img src="docs/assets/analysis-pipeline.png" alt="Analysis Pipeline" width="800">
</p>

### Refactoring Agent

Tool-calling agent executes each step with test verification:

<p align="center">
  <img src="docs/assets/refactoring-agent.png" alt="Refactoring Agent" width="600">
</p>

---

## Architecture

### System Overview

<p align="center">
  <img src="docs/assets/system-architecture.png" alt="System Architecture" width="700">
</p>

> **Editable Diagrams**: Source files available in [`docs/diagrams/`](docs/diagrams/) — open in [Excalidraw](https://excalidraw.com) to customize, or run `node scripts/export-diagrams.mjs` to re-export PNGs.

### Directory Structure

```
src/
├── agents/           # LLM-powered agents
│   ├── analyzer_agent.py    # Interprets analysis results
│   └── researcher_agent.py  # Web search for stuck situations
├── analyzer/         # Static analysis
│   ├── java_parser.py       # Tree-sitter AST parsing
│   └── smell_detector.py    # God class, long method detection
├── api/              # Web observatory
│   ├── server.py            # FastAPI + WebSocket
│   └── static/index.html    # Real-time dashboard
├── checkpoint/       # Persistence
│   ├── budget.py            # Cost tracking
│   └── manager.py           # State checkpointing
├── cli/              # Command-line interface
│   ├── main.py              # Typer commands
│   ├── events.py            # Event bus
│   └── dashboard.py         # Rich TUI
├── execution/        # Code execution
│   ├── git_manager.py       # Git operations
│   ├── java_runner.py       # Build/test execution
│   └── sandbox.py           # Docker isolation
├── graphs/           # LangGraph workflows
│   ├── analysis_graph.py
│   ├── planning_graph.py
│   ├── refactoring_graph.py
│   └── marathon.py          # Main orchestrator
├── knowledge/        # Knowledge management
│   ├── graph.py             # Entity/decision storage
│   └── models.py            # Pydantic schemas
├── llm/              # LLM integration
│   └── client.py            # Gemini with retry/budget
├── logging/          # Observability
│   ├── logger.py            # Structured logging
│   └── audit.py             # Decision audit trail
└── tools/            # LangGraph tools
    ├── code_tools.py        # Read/write/search
    ├── git_tools.py         # Commit/rollback
    ├── test_tools.py        # Test execution
    └── research_tools.py    # Web search
```

---

## Quick Start

### Prerequisites

- **Python 3.11+**
- **uv** package manager ([install](https://docs.astral.sh/uv/getting-started/installation/))
- **Docker** (optional, for sandboxed test execution)
- **Gemini API Key** ([get one](https://aistudio.google.com/app/apikey))

### Installation

```bash
# Clone the repository
git clone https://github.com/blacknand/m-agent.git
cd m-agent

# Install dependencies
uv sync

# Set up environment
cp .env.example .env  # Then edit with your API key
# OR
echo "GOOGLE_API_KEY=your-api-key-here" > .env
```

### Usage

```bash
# Initialize workspace from a GitHub repo
uv run untangle init https://github.com/mongobee/mongobee

# Run analysis
uv run untangle analyze

# Generate and review refactoring plan
uv run untangle plan

# Execute refactoring (single cycle)
uv run untangle run

# OR: Full autonomous marathon with web dashboard
uv run untangle run --autonomous --web
# Open http://localhost:8080 to watch in real-time
```

---

## Web Observatory Dashboard

The web dashboard provides real-time visibility into the marathon:

| Panel | Shows |
|-------|-------|
| **Plan Progress** | Completed ✓ / Current ↻ / Pending steps |
| **Files Changed** | Real-time reads and writes |
| **Budget Bar** | Cost tracking with color coding |
| **AI Thinking** | LLM reasoning and tool calls |
| **Event Timeline** | Full audit trail with expandable LLM prompts |

```bash
# Start with web dashboard
uv run untangle run --autonomous --web

# Or standalone observatory (connect to running marathon)
uv run untangle observe --port 8080
```

---

## CLI Reference

| Command | Description |
|---------|-------------|
| `untangle init <repo>` | Initialize workspace from path or git URL |
| `untangle analyze` | Run deep analysis and build knowledge graph |
| `untangle plan` | Generate refactoring plan for approval |
| `untangle run` | Execute single refactoring cycle |
| `untangle run --autonomous` | Marathon mode (analyze→plan→execute→repeat) |
| `untangle run --web` | Enable web observatory at localhost:8080 |
| `untangle run --dashboard` | Enable Rich TUI dashboard |
| `untangle status` | Show current progress and budget |
| `untangle batch <dataset>` | Process multiple repos from YAML |
| `untangle reset` | Clear all state and start fresh |

### Flags

| Flag | Description |
|------|-------------|
| `--autonomous` | Auto-approve plans, run until quality threshold met |
| `--web` / `-w` | Enable web observatory dashboard |
| `--dashboard` / `-d` | Enable Rich TUI dashboard |
| `--sandbox` | Run tests in Docker (default) |
| `--no-sandbox` | Run tests locally |
| `--resume` | Resume from previous marathon state |

---

## Code Smells Detected

UNTANGLE detects and fixes these patterns:

| Smell | Description | Refactoring |
|-------|-------------|-------------|
| **God Class** | Class with too many responsibilities | Extract class |
| **Long Method** | Method > 50 lines | Extract method |
| **Feature Envy** | Method uses another class more than its own | Move method |
| **Data Clumps** | Groups of data that travel together | Extract object |
| **Primitive Obsession** | Overuse of primitives | Replace with objects |
| **Shotgun Surgery** | One change requires many class edits | Move/inline methods |
| **Divergent Change** | One class changed for different reasons | Extract class |
| **Parallel Inheritance** | Subclass requires parallel subclass | Collapse hierarchy |

---

## Outputs

After a marathon run, you'll find:

| Output | Location | Description |
|--------|----------|-------------|
| **Git commits** | `.git/` | Each step = one atomic commit |
| **Savepoints** | `untangle-savepoint/*` tags | Pre-cycle rollback points |
| **Knowledge graph** | `knowledge_graph.json` | Entities, decisions, learnings |
| **Marathon state** | `marathon_state.json` | Cycle history, quality scores |
| **Analysis report** | `analysis_report.md` | LLM-generated priorities |
| **Audit log** | `audit.jsonl` | Compact decision trail |
| **Test failures** | `test_failures/*.txt` | Full output for debugging |
| **Git diffs** | `diffs/*.diff` | Pre-commit diffs |
| **Session log** | `session_debug.log` | Full narrative log |

### Inspect Results

```bash
# View commit history
git log --oneline

# Compare before/after
git diff untangle-savepoint/pre-refactoring HEAD

# View decisions
cat knowledge_graph.json | jq '.decisions'

# View marathon stats
cat marathon_state.json | jq '{cycles: .cycle_count, cost: .total_cost}'
```

---

## Configuration

Copy `.env.example` to `.env` and configure:

```bash
# Required - LLM API
GOOGLE_API_KEY=your-gemini-api-key

# Optional - Research agent web search
TAVILY_API_KEY=your-tavily-key

# Budget limits
MAX_COST_USD=10.0          # Stop if cost exceeds this
MAX_TOKENS=1000000         # Stop if tokens exceed this

# See .env.example for all options
```

---

## Sandboxed Execution

Tests run in Docker by default for safety. The agent writes code on the host, but all builds and tests execute in isolated containers with persistent cache volumes.

Auto-detected infrastructure services:

| Detected Artifact | Service Started |
|-------------------|-----------------|
| `mongo-java-driver` | MongoDB 6 |
| `jedis`, `lettuce-core` | Redis 7 |
| `postgresql` | PostgreSQL 15 |
| `mysql-connector-java` | MySQL 8 |
| `elasticsearch-rest-client` | Elasticsearch 8 |
| `amqp-client` | RabbitMQ 3 |
| `kafka-clients` | Kafka (Confluent) |

---

## Development

```bash
# Run tests
uv run pytest

# Type checking
uv run mypy src/

# Linting
uv run ruff check src/

# Format code
uv run ruff format src/
```

See [CHECKLIST.md](CHECKLIST.md) for task breakdown and [DEVLOG.md](DEVLOG.md) for development history.

---

## Demo Results

Tested on [mongobee](https://github.com/mongobee/mongobee), a MongoDB migration library with several god classes:

| Metric | Before | After |
|--------|--------|-------|
| **Classes** | 12 | 16 |
| **Commits** | — | 20 atomic refactoring commits |
| **Extractions** | — | `LockDao`, `MongobeeRunner`, `ChangeLogService`, `ChangeLogScanner` |
| **Tests** | All passing | All passing |
| **Cost** | — | ~$2.50 USD |

---

## Roadmap

- [x] Java support (Tree-sitter AST parsing)
- [x] Web observatory dashboard (FastAPI + WebSocket)
- [x] Docker sandboxing with persistent caches
- [x] Auto-infrastructure provisioning (MongoDB, Redis, PostgreSQL, etc.)
- [x] LangGraph-based agent orchestration
- [x] Knowledge graph persistence
- [ ] Python support
- [ ] JavaScript/TypeScript support
- [ ] VS Code extension
- [ ] GitHub Action for CI/CD
- [ ] Automatic PR creation
- [ ] Before/after metrics comparison report

---

## Contributing

Contributions welcome! See [CHECKLIST.md](CHECKLIST.md) for the task breakdown and [DEVLOG.md](DEVLOG.md) for development history.

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## License

MIT — see [LICENSE](LICENSE) for details.

---

<p align="center">
  <strong>UNTANGLE: Because life is too short to refactor manually.</strong>
</p>

<p align="center">
  <sub>Built with Gemini, LangGraph, and a healthy disregard for technical debt.</sub>
</p>

<p align="center">
  <a href="https://github.com/blacknand/m-agent/issues/new?template=bug_report.md">Report Bug</a> •
  <a href="https://github.com/blacknand/m-agent/issues/new?template=feature_request.md">Request Feature</a> •
  <a href="https://github.com/blacknand/m-agent/discussions">Discussions</a>
</p>
