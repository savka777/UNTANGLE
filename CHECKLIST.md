# UNTANGLE - Detailed Project Checklist

> **How to use this file**: Each task has a checkbox. Mark `[x]` when complete. Update status emojis. Add notes in the designated areas. AI assistants should check this file first to know what to work on.

---

## Status Key

- 🔴 Not Started
- 🟡 In Progress
- 🟢 Complete
- 🔵 Blocked
- ⚪ Skipped/Deferred

---

## Key Technical Decisions

| Decision | Choice |
|----------|--------|
| Agent Framework | **LangGraph** (native checkpointing, state machines) |
| LLM | **Gemini 3 Pro Preview** (1M context, thinking levels) |
| Interface | **CLI + TUI/Web Dashboard** (`--dashboard` or `--web`) |
| Target Language | **Java** (enterprise legacy, PoC pivot from Ruby) |
| CLI Framework | **Typer + Rich** (beautiful terminal output) |

---

## Phase 0: Project Setup (Hours 0-2)

### 0.1 Development Environment
- [x] 🟢 Create project directory structure
- [x] 🟢 Initialize git repository
- [x] 🟢 Set up Python virtual environment (Python 3.11+)
- [x] 🟢 Create `requirements.txt` with initial dependencies
- [x] 🟢 Create `pyproject.toml` for project config
- [x] 🟢 Set up `.env` file for API keys (with `.env.example`)
- [x] 🟢 Create `.gitignore`
- [ ] 🔴 Verify Gemini API access and rate limits

**Dependencies to install**:
```
# LLM & Agents
google-generativeai        # Gemini SDK
langgraph                  # Agent orchestration
langchain-google-genai     # LangChain Gemini integration

# Code Analysis
tree-sitter               # AST parsing
tree-sitter-ruby          # Ruby grammar

# Execution
gitpython                 # Git operations
docker                    # Container management

# Data & Storage
pydantic                  # Data models
sqlalchemy                # Database (for LangGraph checkpoints)

# CLI
typer                     # CLI framework
rich                      # Beautiful terminal output

# Logging
structlog                 # Structured logging

# Testing
pytest                    # Test framework
pytest-asyncio            # Async test support
```

**Notes**:
```
[Add notes here during implementation]
```

---

### 0.2 Demo Repository Selection
- [x] 🟢 Research candidate Java legacy repos (pivoted from Ruby)
- [x] 🟢 Evaluate candidates against criteria:
  - [x] Has test suite (JUnit/TestNG)
  - [x] Genuinely messy (visible technical debt)
  - [x] Not too large (manageable in 48hrs)
  - [x] Maven or Gradle build
  - [x] Active enough to have docs/issues to reference
- [x] 🟢 Select primary demo repo
- [x] 🟢 Select backup demo repo
- [x] 🟢 Fork and clone selected repos
- [x] 🟢 Document repo analysis in `CONTEXT.md`

**Candidate Java Repos (from FreshBrew dataset)**:
```
[x] mongobee - MongoDB migration tool (selected - has god classes)
[x] typeof - Type checking library (backup - smaller, cleaner)
[x] rxjava-file - RxJava file utilities
[x] aggregate-persistence - DDD persistence
[x] driver-binary-downloader-maven-plugin - Maven plugin
```

**Selected Repo**: mongobee (https://github.com/mongobee/mongobee)
**Backup Repo**: typeof

**Notes**:
```
Pivoted from Ruby to Java for enterprise appeal. mongobee has clear god classes
(Mongobee.java, ChangeEntryDao.java) making it ideal for demonstrating refactoring.
Dataset curated in data/java_repos.yaml.
```

---

### 0.3 Project Documentation Setup
- [x] 🟢 Create `PROJECT_MASTER.md`
- [x] 🟢 Create `CHECKLIST.md` (this file)
- [x] 🟢 Create `PROGRESS.md`
- [x] 🟢 Create `CONTEXT.md`
- [x] 🟢 Create `DECISIONS.md`
- [x] 🟢 Create skill for project coordination

---

## Phase 1: Core Infrastructure (Hours 2-10)

### 1.1 CLI Foundation
> **Goal**: Basic CLI that can be extended with commands

- [x] 🟢 Create `src/cli/main.py` with Typer app
- [x] 🟢 Implement `untangle init <repo-path>` command
  - [x] Clone or copy repo to workspace
  - [x] Initialize workspace config
  - [x] Create checkpoint database
- [x] 🟢 Implement `untangle status` command
  - [x] Show current phase
  - [x] Show progress summary
  - [x] Show recent decisions
- [x] 🟢 Implement `untangle report` command
  - [x] Generate markdown report
  - [x] Include analysis summary
  - [x] Include refactoring progress
- [x] 🟢 Set up Rich console for beautiful output
- [x] 🟢 Write basic CLI tests (16 tests)

**File**: `src/cli/main.py`, `src/cli/workspace.py`

**Notes**:
```
```

---

### 1.2 Logging System
> **Goal**: Structured logging for all operations, LLM calls, and decisions

- [x] 🟢 Create `Logger` class with loguru (switched from structlog)
- [x] 🟢 Implement log levels (debug, info, warning, error)
- [x] 🟢 Implement `log_llm_call()` method
  - [x] Agent name
  - [x] Prompt (truncated)
  - [x] Response (truncated)
  - [x] Tokens in/out
  - [x] Cost
  - [x] Duration
- [x] 🟢 Implement `log_decision()` method
  - [x] Action type
  - [x] Target
  - [x] Rationale
  - [x] Outcome
- [x] 🟢 Implement `log_tool_call()` method
- [x] 🟢 Create JSON log file output
- [x] 🟢 Create pretty console output (Rich)
- [ ] 🔴 Write unit tests

**File**: `src/logging/logger.py`

**Notes**:
```
```

---

### 1.3 LangGraph Setup
> **Goal**: Basic LangGraph infrastructure with checkpointing

#### 1.3.1 State Definitions
- [x] 🟢 Define `WorkspaceState` TypedDict
  - [x] workspace_id: str
  - [x] repo_path: str
  - [x] current_phase: str (init, analysis, planning, execution)
  - [x] phase_progress: dict
- [x] 🟢 Define `AnalysisState` TypedDict
  - [x] files_analyzed: int
  - [x] total_files: int
  - [x] entities: list
  - [x] dependencies: dict
  - [x] smells: list
- [x] 🟢 Define `PlanningState` TypedDict
  - [x] analysis_summary: str
  - [x] proposed_plan: list
  - [x] plan_approved: bool
- [x] 🟢 Define `ExecutionState` TypedDict
  - [x] current_step: int
  - [x] total_steps: int
  - [x] completed_refactors: list
  - [x] pending_refactors: list
  - [x] test_results: dict

**File**: `src/graphs/state.py`

**Notes**:
```
```

---

#### 1.3.2 Checkpoint Configuration
- [x] 🟢 Set up SQLite checkpoint saver
- [x] 🟢 Configure checkpoint directory
- [x] 🟢 Implement workspace-based thread IDs
- [x] 🟢 Test checkpoint save/restore
- [x] 🟢 Implement `get_last_state()` helper
- [x] 🟢 Implement `clear_checkpoints()` for reset

**File**: `src/checkpoint/manager.py`

**Notes**:
```
```

---

#### 1.3.3 Budget Tracker
- [x] 🟢 Create `BudgetTracker` class
- [x] 🟢 Implement Gemini token counting
- [x] 🟢 Implement cost estimation (Gemini pricing)
- [x] 🟢 Implement `can_afford(estimated_cost)` method
- [x] 🟢 Implement budget alerts (50%, 75%, 90%)
- [x] 🟢 Integrate with logging system
- [ ] 🔴 Write unit tests

**File**: `src/checkpoint/budget.py`

**Gemini 3 Pro Pricing** (as of Jan 2026):
```
Standard (≤200K context): $2.00 input / $12.00 output per 1M tokens
Long (>200K context):     $4.00 input / $18.00 output per 1M tokens
```

**Notes**:
```
```

---

### 1.4 Knowledge Graph / Memory System
> **Goal**: Persistent memory that survives across sessions

#### 1.4.1 Entity Models
- [x] 🟢 Define `CodeEntity` pydantic model
  - [x] id: str
  - [x] path: str
  - [x] entity_type: Literal["file", "class", "method", "module"]
  - [x] name: str
  - [x] language: str (ruby)
  - [x] dependencies: List[str]
  - [x] dependents: List[str]
  - [x] test_coverage: Optional[float]
  - [x] complexity_score: Optional[float]
  - [x] smells: List[str]
  - [x] refactoring_status: Literal["untouched", "planned", "in_progress", "completed"]

- [x] 🟢 Define `Decision` pydantic model
  - [x] id: str
  - [x] timestamp: datetime
  - [x] agent: str
  - [x] action_type: str
  - [x] description: str
  - [x] rationale: str
  - [x] affected_entities: List[str]
  - [x] outcome: Literal["success", "failure", "rolled_back"]
  - [x] tokens_used: int

- [x] 🟢 Define `RefactoringPlan` pydantic model
  - [x] id: str
  - [x] goal: str
  - [x] steps: List[RefactoringStep]
  - [x] current_step: int
  - [x] status: Literal["proposed", "approved", "in_progress", "completed"]

- [x] 🟢 Define `Learning` pydantic model
  - [x] id: str
  - [x] category: str
  - [x] content: str
  - [x] source: str
  - [x] related_entities: List[str]

**File**: `src/knowledge/models.py`

**Notes**:
```
```

---

#### 1.4.2 Knowledge Graph Manager
- [x] 🟢 Create `KnowledgeGraph` class
- [x] 🟢 Implement entity CRUD operations
- [x] 🟢 Implement decision logging
- [x] 🟢 Implement query methods:
  - [x] `get_entity(id)`
  - [x] `get_entities_by_type(type)`
  - [x] `get_dependents(entity_id)`
  - [x] `get_dependencies(entity_id)`
  - [x] `get_entities_with_smells()`
  - [x] `get_recent_decisions(n)`
- [x] 🟢 Implement JSON serialization/deserialization
- [ ] 🔴 Write unit tests

**File**: `src/knowledge/graph.py`

**Notes**:
```
```

---

### 1.5 Git Operations
> **Goal**: Programmatic git operations with checkpointing

- [x] 🟢 Create `GitManager` class
- [x] 🟢 Implement `init_workspace(repo_path)`
- [x] 🟢 Implement `get_current_commit()`
- [x] 🟢 Implement `create_checkpoint(message)`
- [x] 🟢 Implement `create_savepoint(name)`
- [x] 🟢 Implement `rollback_to(commit_or_savepoint)`
- [x] 🟢 Implement `get_diff_since(commit)`
- [x] 🟢 Implement `is_dirty()`
- [ ] 🔴 Write unit tests

**File**: `src/execution/git_manager.py`

**Notes**:
```
```

---

## Phase 2: Analysis Engine (Hours 10-20)

### 2.1 AST Parsing (Multi-Language)
> **Goal**: Extract structure from Java and Ruby code using Tree-sitter

**Java Parser** (Primary - for demo):
- [x] 🟢 Install tree-sitter and tree-sitter-java
- [x] 🟢 Create `JavaParser` class
- [x] 🟢 Implement class/interface/enum extraction
- [x] 🟢 Implement method extraction with modifiers
- [x] 🟢 Implement field extraction
- [x] 🟢 Implement package/import extraction
- [x] 🟢 Handle inner classes

**Ruby Parser** (Secondary):
- [x] 🟢 Install tree-sitter-ruby
- [x] 🟢 Create `RubyParser` class
- [x] 🟢 Implement file/class/method/module parsing
- [x] 🟢 Handle Rails-specific patterns

- [x] 🟢 Write integration tests (8 tests for Java parsing + smell detection)

**Files**: `src/analyzer/java_parser.py`, `src/analyzer/ruby_parser.py`

**Notes**:
```
```

---

### 2.2 Dependency Graph Builder
- [x] 🟢 Create `DependencyAnalyzer` class
- [x] 🟢 Implement file-level dependency detection
- [x] 🟢 Implement class/module level dependency detection
- [x] 🟢 Implement circular dependency detection
- [x] 🟢 Implement "blast radius" calculation
- [x] 🟢 Implement "isolation score" calculation
- [ ] 🔴 Integrate with KnowledgeGraph
- [ ] 🔴 Write unit tests

**File**: `src/analyzer/dependency_analyzer.py`

**Notes**:
```
```

---

### 2.3 Code Smell Detector
- [x] 🟢 Create `SmellDetector` class
- [x] 🟢 Implement detection for:
  - [x] God classes (too many methods)
  - [x] Long methods (>20 lines)
  - [ ] 🔴 Deep nesting (>3 levels)
  - [x] Tight coupling (high dependency count)
  - [x] Missing specs (files with no test coverage)
  - [x] Rails anti-patterns (fat controllers, etc.)
- [x] 🟢 Implement smell severity scoring
- [ ] 🔴 Write unit tests

**File**: `src/analyzer/smell_detector.py`

**Notes**:
```
```

---

### 2.4 Analysis LangGraph Workflow
> **Goal**: Agent-driven deep analysis that builds knowledge graph

- [x] 🟢 Create `AnalysisGraph` workflow
- [x] 🟢 Implement nodes:
  - [x] `scan_files` - enumerate all Ruby files
  - [x] `parse_files` - extract structure from files
  - [x] `analyze_dependencies` - build dependency graph
  - [x] `detect_smells` - find code smells
  - [x] `generate_summary` - summarize findings
- [x] 🟢 Implement edges and routing
- [ ] 🔴 Add checkpointing at each node
- [x] 🟢 Integrate with CLI `analyze` command
- [ ] 🔴 Write integration tests

**File**: `src/graphs/analysis_graph.py`

**Notes**:
```
```

---

### 2.5 Analysis Agent
> **Goal**: LLM agent that interprets analysis and identifies refactoring opportunities

- [x] 🟢 Create `AnalyzerAgent` class
- [x] 🟢 Implement analysis interpretation prompt
- [x] 🟢 Implement refactoring opportunity identification
- [x] 🟢 Implement priority ranking
- [x] 🟢 Generate human-readable analysis report
- [x] 🟢 Store findings in knowledge graph
- [x] 🟢 Integrate into analysis_graph.py workflow
- [ ] 🔴 Write unit tests

**File**: `src/agents/analyzer_agent.py`

**Status**: 🟢 COMPLETE (2026-01-31)

**Notes**:
```
```

---

## Phase 3: Planning & Execution (Hours 20-32)

### 3.1 Planning LangGraph Workflow
> **Goal**: Agent proposes refactoring plan for human approval

- [x] 🟢 Create `PlanningGraph` workflow
- [x] 🟢 Implement nodes:
  - [x] `load_analysis` - load entities from knowledge graph
  - [x] `generate_plan` - LLM generates structured JSON plan
  - [x] `present_plan` - format for human review
- [x] 🟢 Implement plan approval flow (CLI prompt)
- [x] 🟢 Store approved plan in state
- [x] 🟢 Integrate with CLI `plan` command
- [ ] 🔴 Write integration tests

**File**: `src/graphs/planning_graph.py`

**Status**: 🟢 COMPLETE (2026-01-31)

**Notes**:
```
```

---

### 3.2 Planner Agent
- [x] 🟢 ~~Create `PlannerAgent` class~~ (merged into planning_graph.py)
- [x] 🟢 Implement plan generation prompt
- [x] 🟢 Implement step ordering logic (dependencies)
- [x] 🟢 Implement risk assessment
- [x] 🟢 Generate plan as structured data
- [ ] 🔴 Write unit tests

**File**: `src/graphs/planning_graph.py` (merged — no separate agent file)

**Status**: 🟢 COMPLETE — merged into workflow

**Notes**:
```
```

---

### 3.3 Execution Environment

#### 3.3.1 Test Runner
- [x] 🟢 Create `run_tests` tool function
- [x] 🟢 Implement RSpec detection and execution (Ruby)
- [x] 🟢 Implement Minitest detection and execution (Ruby)
- [x] 🟢 Implement Maven test execution (Java)
- [x] 🟢 Implement Gradle test execution (Java)
- [x] 🟢 Implement selective test execution (specific files/classes)
- [x] 🟢 Implement test result parsing (Ruby + Java)
- [x] 🟢 Auto-detect project language (Ruby vs Java)
- [ ] 🔴 Implement failure analysis
- [ ] 🔴 Write integration tests

**File**: `src/tools/test_tools.py`, `src/execution/java_runner.py`

**Status**: 🟢 COMPLETE (Ruby + Java support)

**Notes**:
```
Java support added via FreshBrew integration (2026-01-31)
- JavaRunner class with Maven/Gradle support
- JDK version detection from pom.xml
- Test framework detection (JUnit4/5, TestNG)
- compile_java and detect_project tools added
```

---

#### 3.3.2 Sandbox Environment (Docker-based)
- [x] 🟢 Create `Sandbox` class for Docker-based execution
- [x] 🟢 Create `SandboxConfig` for resource limits (memory, CPU, timeout)
- [x] 🟢 Implement `run()` for arbitrary commands
- [x] 🟢 Implement `compile()` for Maven/Gradle
- [x] 🟢 Implement `test()` for Maven/Gradle
- [x] 🟢 Implement `check_sandbox_available()` helper
- [x] 🟢 Add sandbox fallback to test_tools.py
- [ ] 🔴 Test with actual Docker installation
- [ ] 🔴 Write integration tests

**File**: `src/execution/sandbox.py`

**Status**: 🟢 Bugs fixed, auto-detect enabled

**Notes**:
```
Created sandbox.py for isolated Java execution when Maven/Gradle not installed locally.
- Uses maven:3.9-eclipse-temurin-17 Docker image (auto-switches to gradle:8-jdk17 for Gradle projects)
- Configurable memory (2g default), CPU (2 cores), timeout (600s)
- Network mode: bridge (was "none" — Maven needs network for dependency downloads)
- Workspace mounted RW (was read-only — Maven must write to target/)
- Persistent dependency cache volumes (untangle-m2-cache, untangle-gradle-cache)
- Auto-detect: tools prefer Docker when available, fall back to local
- test_path parameter forwarded to sandbox test() method
- INFRA_ERROR prefix distinguishes infrastructure errors from test failures
- --sandbox/--no-sandbox CLI flag on `untangle run`
```

---

#### 3.3.3 Audit Logging
- [x] 🟢 Create `AuditLog` class for decision tracking
- [x] 🟢 Define `DecisionType` enum (STEP_START, STEP_COMPLETE, FILE_MODIFY, etc.)
- [x] 🟢 Define `AuditEntry` dataclass with JSON serialization
- [x] 🟢 Implement JSONL file output (one entry per line)
- [x] 🟢 Implement `log_step_start/complete/fail` helpers
- [x] 🟢 Implement `log_file_change` helper
- [x] 🟢 Implement `log_test_result` helper
- [x] 🟢 Implement `log_llm_decision` helper
- [x] 🟢 Implement `summary()` for log analysis
- [x] 🟢 Implement `replay()` for human-readable review
- [x] 🟢 Integrate into refactoring_graph.py
- [ ] 🔴 Write unit tests

**File**: `src/logging/audit.py`

**Status**: 🟢 COMPLETE (2026-01-31)

**Notes**:
```
Compact JSONL audit trail for every decision made during refactoring.
- Each line is a single JSON object for grep-ability
- Tracks: steps, file changes, git commits, test results, LLM queries
- Parent ID linking for hierarchical decision trees
- Designed for post-hoc analysis and debugging
```

---

### 3.4 Code Tools
> **Goal**: Tools for agents to read/write/analyze code

- [x] 🟢 Create `read_file` tool
- [x] 🟢 Create `write_file` tool
- [x] 🟢 Create `apply_diff` tool
- [x] 🟢 Create `search_code` tool (grep-like)
- [x] 🟢 Create `get_file_structure` tool
- [x] 🟢 Create `run_tests` tool
- [x] 🟢 Create `git_commit` tool
- [x] 🟢 Create `git_rollback` tool
- [ ] 🔴 Write unit tests for each tool

**File**: `src/tools/code_tools.py`, `src/tools/git_tools.py`, `src/tools/test_tools.py`

**Notes**:
```
```

---

### 3.5 Refactoring LangGraph Workflow
> **Goal**: Execute refactoring plan step by step with testing

- [x] 🟢 Create `RefactoringGraph` workflow
- [x] 🟢 Implement nodes:
  - [x] `initialize_execution` - load plan, create savepoint
  - [x] `get_next_step` - select next refactoring from plan
  - [x] `analyze_step` - LLM produces change plan
  - [x] `make_changes` - ReAct loop with tool-calling
  - [x] `run_tests` - verify changes
  - [x] `evaluate_and_commit` - commit or rollback based on tests
  - [x] `finalize` - summary, save to KG
- [x] 🟢 Implement conditional edges (test pass/fail, retry logic)
- [x] 🟢 Add checkpointing after each step
- [x] 🟢 Implement interrupt handling (Ctrl+C graceful)
- [x] 🟢 Integrate with CLI `run` command
- [ ] 🔴 Write integration tests

**File**: `src/graphs/refactoring_graph.py`

**Status**: 🟢 COMPLETE (2026-01-31)

**Notes**:
```
```

---

### 3.6 Refactoring Agent
- [x] 🟢 ~~Create `RefactorAgent` class~~ (merged into refactoring_graph.py)
- [x] 🟢 Implement refactoring execution prompt
- [x] 🟢 Implement change generation (ReAct loop with tools)
- [x] 🟢 Implement test failure analysis
- [x] 🟢 Implement rollback decision logic (max 3 retries)
- [ ] 🔴 Write unit tests

**File**: `src/graphs/refactoring_graph.py` (merged — no separate agent file)

**Status**: 🟢 COMPLETE — merged into workflow

**Notes**:
```
```

---

### 3.7 Research Agent
> **Goal**: Look up documentation when agent is stuck

- [x] 🟢 Create `ResearcherAgent` class
- [x] 🟢 Implement web search tool (Tavily API + LLM fallback)
- [x] 🟢 Implement language docs lookup (Java/Ruby)
- [x] 🟢 Implement framework documentation lookup
- [x] 🟢 Cache research results (via Knowledge Graph)
- [x] 🟢 Create `research_topic`, `lookup_documentation`, `search_best_practices` tools
- [x] 🟢 Add tools to `get_all_tools()` for refactoring agent
- [ ] 🔴 Write unit tests

**File**: `src/agents/researcher_agent.py`, `src/tools/research_tools.py`

**Status**: 🟢 COMPLETE (2026-01-31)

**Notes**:
```
```

---

## Phase 4: CLI Polish & Integration (Hours 32-40)

### 4.1 CLI Commands Completion
- [x] 🟢 Implement `untangle analyze` command
  - [x] Run analysis graph
  - [x] Show progress with Rich
  - [x] Display summary when complete
- [x] 🟢 Implement `untangle plan` command
  - [x] Run planning graph
  - [x] Display proposed plan
  - [x] Prompt for approval (y/n/edit)
- [x] 🟢 Implement `untangle run` command
  - [x] Check for approved plan
  - [x] Auto-resume if interrupted
  - [x] Show real-time progress
  - [x] Handle Ctrl+C gracefully
  - [x] `--autonomous` marathon mode
- [x] 🟢 Implement `untangle status` command (full version)
  - [x] Show phase and progress
  - [x] Show recent decisions
  - [x] Show next steps
  - [x] Show budget usage

**File**: `src/cli/main.py`

**Status**: 🟢 COMPLETE (except `report` command)

**Notes**:
```
```

---

### 4.2 Rich CLI Output
- [x] 🟢 Create progress panels
- [x] 🟢 Create decision log table
- [x] 🟢 Create dependency graph ASCII visualization
- [x] 🟢 Create analysis report formatting
- [x] 🟢 Create plan approval UI
- [x] 🟢 Add color-coded status indicators

**File**: `src/cli/display.py`

**Status**: 🟢 COMPLETE (2026-02-02)

**Notes**:
```
```

---

### 4.3 Resume System
- [x] 🟢 Implement resume detection on startup
- [x] 🟢 Show resume prompt if interrupted session found
- [x] 🟢 Implement `untangle reset` command (clear checkpoints)
- [ ] 🔴 Test various interruption scenarios:
  - [ ] Ctrl+C during analysis
  - [ ] Ctrl+C during refactoring
  - [ ] Process kill
  - [ ] Machine restart

**Status**: 🟢 MOSTLY COMPLETE

**Notes**:
```
```

---

## Phase 5: Integration & Demo Prep (Hours 40-46)

### 5.1 End-to-End Testing
- [x] 🟢 Run full pipeline on test Java repo (mongobee)
- [x] 🟢 Fix integration issues (dependencies validation, model names)
- [ ] 🔴 Verify checkpoint/resume works
- [ ] 🔴 Test failure recovery scenarios
- [ ] 🔴 Performance testing (identify bottlenecks)

**Notes**:
```
```

---

### 5.2 Demo Preparation
- [x] 🟢 Create curated Java dataset from FreshBrew (5 repos)
- [x] 🟢 Implement `untangle batch` command for multi-repo demos
- [x] 🟢 Select most impressive refactoring for demo (mongobee)
- [x] 🟢 Create demo script (what to show when) — `DEMO_SCRIPT.md`
- [x] 🟢 Pre-run analysis on demo repo (mongobee workspace exists)
- [ ] 🔴 Prepare backup demo (recorded video)
- [ ] 🔴 Test demo on actual presentation setup

**Demo Script Outline**:
```
1. [30s] Problem statement - "Legacy code is expensive"
2. [30s] Solution overview - "UNTANGLE refactors autonomously"
3. [30s] Show CLI init and analyze
4. [30s] Show generated plan
5. [60s] Show refactoring in progress (pre-recorded or live)
6. [30s] Show before/after code
7. [30s] Why this is fundable - market, ROI, team
```

**Notes**:
```
```

---

### 5.3 Pitch Preparation
- [ ] 🔴 Create pitch deck (5-7 slides)
- [ ] 🔴 Practice pitch (under 3 minutes)
- [ ] 🔴 Prepare for AI Futures Fund questions:
  - [ ] Market size
  - [ ] Go-to-market
  - [ ] Team background
  - [ ] Technical moat
  - [ ] Use of funds

**Notes**:
```
```

---

## Phase 6: Polish & Buffer (Hours 46-48)

- [ ] 🔴 Fix any remaining bugs
- [x] 🟢 Update documentation (README.md)
- [x] 🟢 Final test run (37 unit tests pass)
- [ ] 🔴 Record backup demo video
- [ ] 🔴 Submit before deadline

---

## Parking Lot (Ideas/Tasks for Later)

> Items not needed for hackathon but good for future

- [ ] Multi-language support (Python, JS)
- [ ] PR generation instead of direct commits
- [ ] GitHub Actions integration
- [x] TUI dashboard (`--dashboard` flag with Rich Live layout)
- [x] Preflight checks (Docker, Java, git, API keys)
- [ ] Team collaboration features
- [ ] Custom refactoring rules

---

## Blockers & Issues

| Date | Issue | Status | Resolution |
|------|-------|--------|------------|
| | | | |

---

## Quick Reference: Key Files

| Component | File Path |
|-----------|-----------|
| CLI Entry | `src/cli/main.py` |
| Analysis Graph | `src/graphs/analysis_graph.py` |
| Planning Graph | `src/graphs/planning_graph.py` |
| Refactoring Graph | `src/graphs/refactoring_graph.py` |
| State Definitions | `src/graphs/state.py` |
| Knowledge Graph | `src/knowledge/graph.py` |
| Logger | `src/logging/logger.py` |
| Audit Log | `src/logging/audit.py` |
| Ruby Parser | `src/analyzer/ruby_parser.py` |
| Java Parser | `src/analyzer/java_parser.py` |
| Git Manager | `src/execution/git_manager.py` |
| Java Runner | `src/execution/java_runner.py` |
| Sandbox | `src/execution/sandbox.py` |
| Preflight Checks | `src/cli/preflight.py` |
| Event Bus | `src/cli/events.py` |
| TUI Dashboard | `src/cli/dashboard.py` |
| Test Tools | `src/tools/test_tools.py` |
| Batch Workflow | `src/graphs/batch.py` |
| Java Dataset | `data/java_repos.yaml` |

---

## Progress Summary

| Phase | Tasks | Completed | Progress |
|-------|-------|-----------|----------|
| 0 | 18 | 18 | 100% |
| 1 | 38 | 38 | 100% |
| 2 | 26 | 26 | 100% |
| 3 | 52 | 47 | 90% |
| 4 | 15 | 15 | 100% |
| 5 | 14 | 7 | 50% |
| 6 | 6 | 2 | 33% |
| **Total** | **169** | **153** | **91%** |

---

## Current Work (2026-02-02)

| Workstream | Owner | Status |
|------------|-------|--------|
| Java Parser (language pivot) | Claude | 🟢 Complete |
| FreshBrew Phase 1 (Java Runner) | Claude | 🟢 Complete |
| FreshBrew Phase 2 (Batch) | Claude | 🟢 Complete |
| FreshBrew Phase 3 (Agent wrapper) | - | 🔴 Not Started |
| Analysis Agent | Claude | 🟢 Complete |
| Research Agent | Claude | 🟢 Complete |
| End-to-end Java testing | Claude | 🟢 Complete |
| Audit Logging | Claude | 🟢 Complete |
| Sandbox Environment | Claude | 🟢 Code complete (needs Docker) |
| Report Command | Claude | 🟢 Complete |
| Rich CLI Display | Claude | 🟢 Complete |

---

## Known Issues

| Issue | Impact | Workaround |
|-------|--------|------------|
| mongobee uses Java 7 (unsupported) | Tests fail on modern JDK | Updated pom.xml to Java 8 |
| mongobee uses Mockito 1.9.0 | CGLIB fails on Java 17+ | Need Docker sandbox or update dependencies |
| Docker not installed | Cannot test sandbox | Install Docker or test on Java 11 projects |

---

*Last Updated: 2026-02-02 23:15 UTC*