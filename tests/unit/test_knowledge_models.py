"""Unit tests for knowledge graph models."""

import pytest
from datetime import datetime, timezone

from src.knowledge.models import (
    CodeEntity,
    Decision,
    RefactoringStep,
    RefactoringPlan,
    Learning,
)


class TestCodeEntity:
    """Tests for CodeEntity model."""

    def test_create_entity(self):
        """Test creating a basic code entity."""
        entity = CodeEntity(
            path="src/main.py",
            entity_type="file",
            name="main",
            language="python",
        )
        assert entity.path == "src/main.py"
        assert entity.entity_type == "file"
        assert entity.name == "main"
        assert entity.language == "python"
        assert entity.refactoring_status == "untouched"
        assert len(entity.id) == 12  # UUID hex[:12]

    def test_entity_with_smells(self):
        """Test entity with code smells."""
        entity = CodeEntity(
            path="src/god_class.rb",
            entity_type="class",
            name="GodClass",
            language="ruby",
            smells=["god_class", "long_method"],
            method_count=50,
            line_count=1000,
        )
        assert len(entity.smells) == 2
        assert "god_class" in entity.smells
        assert entity.method_count == 50

    def test_entity_relationships(self):
        """Test entity dependency relationships."""
        entity = CodeEntity(
            path="src/service.py",
            entity_type="class",
            name="Service",
            language="python",
            dependencies=["dep1", "dep2"],
            dependents=["dependent1"],
        )
        assert len(entity.dependencies) == 2
        assert len(entity.dependents) == 1


class TestDecision:
    """Tests for Decision model."""

    def test_create_decision(self):
        """Test creating a decision record."""
        decision = Decision(
            agent="refactoring",
            action_type="extract_class",
            description="Extract LockDao from ChangeEntryDao",
            rationale="Reduces coupling and improves testability",
            affected_entities=["entity1", "entity2"],
        )
        assert decision.agent == "refactoring"
        assert decision.action_type == "extract_class"
        assert decision.outcome == "pending"
        assert len(decision.affected_entities) == 2

    def test_decision_with_cost(self):
        """Test decision with token/cost tracking."""
        decision = Decision(
            agent="planning",
            action_type="generate_plan",
            description="Generated 7-step plan",
            rationale="Based on analysis",
            tokens_used=5000,
            cost_usd=0.05,
            outcome="success",
        )
        assert decision.tokens_used == 5000
        assert decision.cost_usd == 0.05
        assert decision.outcome == "success"


class TestRefactoringPlan:
    """Tests for RefactoringPlan model."""

    def test_create_plan(self):
        """Test creating a refactoring plan."""
        plan = RefactoringPlan(
            goal="Reduce god class complexity",
            summary="Extract 3 classes from Mongobee",
        )
        assert plan.goal == "Reduce god class complexity"
        assert plan.status == "proposed"
        assert plan.current_step == 0
        assert plan.progress == 0.0

    def test_plan_with_steps(self):
        """Test plan with refactoring steps."""
        steps = [
            RefactoringStep(
                order=1,
                action="add_tests",
                target="src/main.java",
                description="Add unit tests",
                estimated_risk="low",
            ),
            RefactoringStep(
                order=2,
                action="extract_class",
                target="src/main.java",
                description="Extract helper class",
                estimated_risk="medium",
                dependencies=["step1"],
            ),
        ]
        plan = RefactoringPlan(
            goal="Refactor main class",
            steps=steps,
        )
        assert len(plan.steps) == 2
        assert plan.progress == 0.0

    def test_plan_progress(self):
        """Test plan progress calculation."""
        steps = [
            RefactoringStep(order=1, action="test", target="a", description="", status="completed"),
            RefactoringStep(order=2, action="test", target="b", description="", status="completed"),
            RefactoringStep(order=3, action="test", target="c", description="", status="pending"),
            RefactoringStep(order=4, action="test", target="d", description="", status="pending"),
        ]
        plan = RefactoringPlan(goal="Test", steps=steps)
        assert plan.progress == 0.5  # 2/4 completed

    def test_plan_next_step(self):
        """Test getting next pending step."""
        steps = [
            RefactoringStep(order=1, action="test", target="a", description="", status="completed"),
            RefactoringStep(order=2, action="test", target="b", description="", status="pending"),
            RefactoringStep(order=3, action="test", target="c", description="", status="pending"),
        ]
        plan = RefactoringPlan(goal="Test", steps=steps)
        next_step = plan.next_step
        assert next_step is not None
        assert next_step.order == 2


class TestLearning:
    """Tests for Learning model."""

    def test_create_learning(self):
        """Test creating a learning record."""
        learning = Learning(
            category="pattern",
            content="This codebase uses the repository pattern",
            source="analysis_agent",
            related_entities=["entity1"],
        )
        assert learning.category == "pattern"
        assert learning.confidence == 1.0
        assert len(learning.related_entities) == 1

    def test_learning_with_low_confidence(self):
        """Test learning with custom confidence."""
        learning = Learning(
            category="domain",
            content="Possibly related to payment processing",
            source="research_agent",
            confidence=0.6,
        )
        assert learning.confidence == 0.6
