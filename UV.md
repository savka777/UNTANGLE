# UV.md — Running the Project

## Prerequisites

- [uv](https://docs.astral.sh/uv/) installed (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
- Python 3.11+

## Setup

```bash
# Install all dependencies (creates .venv automatically)
uv sync --dev
```

## Running Commands

All commands use `uv run` — no need to activate a venv.

### CLI Workflow

```bash
# CLI help
uv run untangle --help

# 1. Initialize a workspace from a local repo or git URL
uv run untangle init /path/to/ruby-repo
uv run untangle init https://github.com/org/repo.git --name my-project

# 2. Check workspace status
uv run untangle status

# 3. Run analysis — full LangGraph pipeline (scan → parse → deps → smells → summary)
uv run untangle analyze

# 4. Generate refactoring plan (not yet wired)
uv run untangle plan

# 5. Execute refactoring (not yet wired)
uv run untangle run
uv run untangle run --resume  # resume from checkpoint
```

### Using Tools Directly (Python)

```python
from src.tools import get_all_tools
from src.tools.code_tools import read_file, write_file, apply_diff, search_code, get_file_structure
from src.tools.git_tools import git_commit, git_rollback, git_status, git_diff
from src.tools.test_tools import run_tests

# Every tool takes workspace_path as its first argument
result = read_file.invoke({"workspace_path": "/path/to/repo", "file_path": "app/models/user.rb"})
result = search_code.invoke({"workspace_path": "/path/to/repo", "pattern": "class.*Controller"})
result = get_file_structure.invoke({"workspace_path": "/path/to/repo"})
result = git_status.invoke({"workspace_path": "/path/to/repo"})

# All tools as a list (for LangGraph ToolNode or agent.bind_tools)
tools = get_all_tools()
```

### Using Analyzers Directly (Python)

```python
from src.analyzer.ruby_parser import RubyParser
from src.analyzer.smell_detector import SmellDetector
from src.analyzer.dependency_analyzer import DependencyAnalyzer

parser = RubyParser()
files = parser.parse_directory("/path/to/ruby-repo")

sd = SmellDetector()
smell_report = sd.analyze_directory("/path/to/ruby-repo")

da = DependencyAnalyzer()
dep_report = da.analyze_directory("/path/to/ruby-repo")
```

## Managing Dependencies

```bash
# Add a new dependency
uv add <package>

# Add a dev-only dependency
uv add --dev <package>

# Remove a dependency
uv remove <package>

# Update all dependencies
uv lock --upgrade
uv sync --dev

# Update a specific package
uv lock --upgrade-package <package>
uv sync --dev
```

## Running Tests

```bash
uv run pytest
uv run pytest --cov=src
uv run pytest tests/test_specific.py -v
```

## Linting

```bash
uv run ruff check src/
uv run ruff format src/
```

## Environment Variables

Copy `.env.example` to `.env` and fill in your API keys:

```bash
cp .env.example .env
```

Required:
- `GEMINI_API_KEY` — Google Gemini 3 Pro API key

Optional:
- `MAX_TOKENS` — token budget limit (default: 1000000000)
- `MAX_COST_USD` — cost budget limit (default: 100.0)
- `CHECKPOINT_DIR` — checkpoint storage path (default: ./checkpoints)
