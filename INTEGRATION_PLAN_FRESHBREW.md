# FreshBrew Integration Plan

> **Goal**: Integrate FreshBrew's Java migration benchmark infrastructure into UNTANGLE to accelerate Java support and enable benchmarking.

---

## Overview

[FreshBrew](https://github.com/mrcabbage972/freshbrew) is a benchmark framework for evaluating AI agents on Java JDK migrations. It provides:

- **Agent Interface**: Simple `run(prompt) -> response` contract
- **Java Build Infrastructure**: Maven, multiple JDK versions (8, 17, 21)
- **Dataset**: YAML-based repository dataset for testing
- **Test Coverage Analysis**: Validates migrations don't break tests
- **Metrics & Outputs**: Patches, logs, success rates

This aligns perfectly with UNTANGLE's Java pivot.

---

## Integration Phases

### Phase 1: Infrastructure Adoption (Immediate)

**Goal**: Use FreshBrew's build/test infrastructure for UNTANGLE's Java execution environment.

#### Tasks

1. **Clone FreshBrew and study structure**
   ```bash
   git clone https://github.com/mrcabbage972/freshbrew.git /tmp/freshbrew
   ```

2. **Port Maven execution to UNTANGLE's test runner**
   - Adapt `src/tools/test_tools.py` to support Maven (`mvn test`)
   - Add JDK version detection/switching logic
   - Support Gradle as fallback

3. **Add JDK management**
   - Create `src/execution/jdk_manager.py`
   - Support JDK 8, 11, 17, 21
   - Auto-detect project's target version from `pom.xml`

4. **Port coverage measurement**
   - Integrate JaCoCo coverage reporting
   - Add coverage comparison to quality checks

**Files to Create/Modify**:
- `src/tools/test_tools.py` - Add Maven/Gradle support
- `src/execution/jdk_manager.py` - New file for JDK management
- `src/analyzer/java_parser.py` - Partner is already working on this

**Estimated Effort**: 2-3 hours

---

### Phase 2: Dataset Integration (Short-term)

**Goal**: Use FreshBrew's dataset as demo repos and validation targets.

#### Tasks

1. **Import dataset format**
   - Copy/adapt `full_dataset.yaml` structure
   - Create `data/java_repos.yaml` for UNTANGLE

2. **Select demo repos from dataset**
   - Pick 3-5 repos with:
     - Moderate size (< 50 files)
     - Existing test suite
     - Visible code smells
     - Maven-based builds

3. **Create batch testing mode**
   - `untangle batch <dataset.yaml>` command
   - Run analysis → plan → refactor on multiple repos
   - Aggregate metrics

**Files to Create/Modify**:
- `data/java_repos.yaml` - Curated subset of FreshBrew dataset
- `src/cli/main.py` - Add `batch` command
- `src/graphs/batch.py` - New workflow for batch processing

**Estimated Effort**: 2-4 hours

---

### Phase 3: UNTANGLE as FreshBrew Agent (Demo Value)

**Goal**: Wrap UNTANGLE to conform to FreshBrew's Agent interface, enabling direct benchmarking.

#### Tasks

1. **Implement FreshBrew Agent wrapper**
   ```python
   # src/adapters/freshbrew_agent.py
   from java_migration.eval.agent import Agent

   class UntangleAgent(Agent):
       def __init__(self, workspace_path: str):
           self.workspace_path = workspace_path

       def run(self, prompt: str) -> str:
           # Parse prompt for migration target
           # Run UNTANGLE pipeline: analyze → plan → refactor
           # Return generated patch
           from src.graphs.marathon import run_marathon
           result = run_marathon(
               workspace_path=self.workspace_path,
               autonomous=True,
           )
           return self._generate_patch(result)
   ```

2. **Register UNTANGLE in FreshBrew's worker**
   - Add to `_get_agent()` factory method

3. **Run FreshBrew benchmark with UNTANGLE**
   ```bash
   python java_migration/scripts/run_migration.py \
       --agent-config untangle_config.yaml \
       --jdk 17 \
       --num-examples 10
   ```

4. **Compare metrics against baseline agents**
   - Measure: success rate, test coverage retention, patch size

**Files to Create**:
- `src/adapters/freshbrew_agent.py` - UNTANGLE wrapper
- `configs/freshbrew_untangle.yaml` - FreshBrew config for UNTANGLE

**Estimated Effort**: 3-4 hours

---

### Phase 4: Coverage Guard Integration (Quality)

**Goal**: Adopt FreshBrew's coverage validation as UNTANGLE's quality check.

#### Tasks

1. **Port `migration_cov_guard.py` logic**
   - Extract coverage measurement functions
   - Integrate into `src/graphs/refactoring_graph.py`

2. **Add coverage thresholds to quality checks**
   ```python
   # In marathon.py quality_thresholds
   "test_coverage_delta": -5,  # Allow max 5% coverage drop
   ```

3. **Generate coverage reports**
   - Before/after coverage comparison
   - Include in `untangle report` output

**Files to Modify**:
- `src/graphs/marathon.py` - Add coverage to quality thresholds
- `src/tools/test_tools.py` - Add coverage measurement
- `src/cli/main.py` - Include coverage in `report` command

**Estimated Effort**: 2-3 hours

---

## Implementation Priority

| Priority | Phase | Value | Effort |
|----------|-------|-------|--------|
| 🔴 High | Phase 1: Maven/JDK infra | Enables Java testing | 2-3 hrs |
| 🔴 High | Phase 2: Demo repos | Hackathon demo content | 2-4 hrs |
| 🟡 Medium | Phase 3: Benchmarking | Proves UNTANGLE works | 3-4 hrs |
| 🟡 Medium | Phase 4: Coverage | Better quality checks | 2-3 hrs |

**Total Estimated Effort**: 9-14 hours

---

## Quick Start Commands

```bash
# Clone FreshBrew for reference
git clone https://github.com/mrcabbage972/freshbrew.git /tmp/freshbrew

# Study key files
cat /tmp/freshbrew/java_migration/eval/agent.py
cat /tmp/freshbrew/data/migration_datasets/full_dataset.yaml

# Test FreshBrew independently (requires JDK setup)
cd /tmp/freshbrew
poetry install
python java_migration/scripts/run_migration.py --jdk 17 --num-examples 1
```

---

## Risks & Mitigations

| Risk | Mitigation |
|------|------------|
| JDK version conflicts | Use containerized builds (Docker) |
| Dataset repos unavailable | Mirror selected repos locally |
| FreshBrew API changes | Pin to specific commit |
| Build time overhead | Parallel execution, caching |

---

## Success Criteria

1. ✅ UNTANGLE can build and test Java projects via Maven
2. ✅ 3+ FreshBrew dataset repos successfully analyzed
3. ✅ UNTANGLE runs as FreshBrew agent with measured metrics
4. ✅ Coverage validation integrated into quality checks

---

## Next Steps

1. **Immediate**: Clone FreshBrew, study `agent.py` and dataset format
2. **Today**: Port Maven execution to `test_tools.py`
3. **Tomorrow**: Select demo repos, implement batch mode
4. **Demo Day**: Run UNTANGLE on FreshBrew benchmark, show metrics

---

*Created: 2026-01-31*
