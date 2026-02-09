"""Unit tests for KnowledgeGraph."""

import json
import tempfile
from pathlib import Path

import pytest

from src.knowledge.graph import KnowledgeGraph
from src.knowledge.models import CodeEntity, Decision, Learning, RefactoringPlan, RefactoringStep


class TestKnowledgeGraph:
    """Tests for KnowledgeGraph manager."""

    def test_create_empty_graph(self):
        """Test creating an empty knowledge graph."""
        kg = KnowledgeGraph()
        assert kg.entity_count == 0
        assert len(kg.all_entities) == 0
        assert len(kg.all_decisions) == 0

    def test_add_entity(self):
        """Test adding an entity."""
        kg = KnowledgeGraph()
        entity = CodeEntity(
            path="src/main.py",
            entity_type="file",
            name="main",
            language="python",
        )
        result = kg.add_entity(entity)
        assert result.id == entity.id
        assert kg.entity_count == 1

    def test_get_entity(self):
        """Test retrieving an entity by ID."""
        kg = KnowledgeGraph()
        entity = CodeEntity(
            path="src/main.py",
            entity_type="file",
            name="main",
            language="python",
        )
        kg.add_entity(entity)

        retrieved = kg.get_entity(entity.id)
        assert retrieved is not None
        assert retrieved.path == "src/main.py"

    def test_get_entity_by_path(self):
        """Test retrieving an entity by path."""
        kg = KnowledgeGraph()
        entity = CodeEntity(
            path="src/service.py",
            entity_type="file",
            name="service",
            language="python",
        )
        kg.add_entity(entity)

        retrieved = kg.get_entity_by_path("src/service.py")
        assert retrieved is not None
        assert retrieved.name == "service"

    def test_get_entities_by_type(self):
        """Test filtering entities by type."""
        kg = KnowledgeGraph()
        kg.add_entity(CodeEntity(path="a.py", entity_type="file", name="a", language="python"))
        kg.add_entity(CodeEntity(path="b.py", entity_type="file", name="b", language="python"))
        kg.add_entity(CodeEntity(path="c.py", entity_type="class", name="C", language="python"))

        files = kg.get_entities_by_type("file")
        classes = kg.get_entities_by_type("class")

        assert len(files) == 2
        assert len(classes) == 1

    def test_get_entities_with_smells(self):
        """Test filtering entities with code smells."""
        kg = KnowledgeGraph()
        kg.add_entity(CodeEntity(path="a.py", entity_type="file", name="a", language="python"))
        kg.add_entity(CodeEntity(
            path="b.py", entity_type="file", name="b", language="python",
            smells=["god_class"]
        ))
        kg.add_entity(CodeEntity(
            path="c.py", entity_type="file", name="c", language="python",
            smells=["long_method", "high_coupling"]
        ))

        smelly = kg.get_entities_with_smells()
        assert len(smelly) == 2

    def test_update_entity(self):
        """Test updating an entity."""
        kg = KnowledgeGraph()
        entity = CodeEntity(
            path="src/main.py",
            entity_type="file",
            name="main",
            language="python",
            refactoring_status="untouched",
        )
        kg.add_entity(entity)

        updated = kg.update_entity(entity.id, refactoring_status="completed")
        assert updated is not None
        assert updated.refactoring_status == "completed"

    def test_remove_entity(self):
        """Test removing an entity."""
        kg = KnowledgeGraph()
        entity = CodeEntity(path="a.py", entity_type="file", name="a", language="python")
        kg.add_entity(entity)
        assert kg.entity_count == 1

        result = kg.remove_entity(entity.id)
        assert result is True
        assert kg.entity_count == 0

    def test_add_decision(self):
        """Test adding a decision."""
        kg = KnowledgeGraph()
        decision = Decision(
            agent="refactoring",
            action_type="extract_class",
            description="Extract helper",
            rationale="Improve cohesion",
        )
        result = kg.add_decision(decision)
        assert result.id == decision.id
        assert len(kg.all_decisions) == 1

    def test_get_recent_decisions(self):
        """Test getting recent decisions."""
        kg = KnowledgeGraph()
        for i in range(5):
            kg.add_decision(Decision(
                agent="test",
                action_type=f"action_{i}",
                description=f"Decision {i}",
                rationale="Test",
            ))

        recent = kg.get_recent_decisions(3)
        assert len(recent) == 3

    def test_add_learning(self):
        """Test adding a learning."""
        kg = KnowledgeGraph()
        learning = Learning(
            category="pattern",
            content="Uses repository pattern",
            source="analysis",
        )
        result = kg.add_learning(learning)
        assert result.id == learning.id
        assert len(kg.all_learnings) == 1

    def test_get_learnings_by_category(self):
        """Test filtering learnings by category."""
        kg = KnowledgeGraph()
        kg.add_learning(Learning(category="pattern", content="a", source="test"))
        kg.add_learning(Learning(category="pattern", content="b", source="test"))
        kg.add_learning(Learning(category="domain", content="c", source="test"))

        patterns = kg.get_learnings_by_category("pattern")
        assert len(patterns) == 2

    def test_add_plan(self):
        """Test adding a refactoring plan."""
        kg = KnowledgeGraph()
        plan = RefactoringPlan(
            goal="Refactor god class",
            steps=[
                RefactoringStep(order=1, action="test", target="a", description="Add tests"),
            ],
        )
        result = kg.add_plan(plan)
        assert result.id == plan.id
        assert len(kg.all_plans) == 1

    def test_get_active_plan(self):
        """Test getting active plan."""
        kg = KnowledgeGraph()
        kg.add_plan(RefactoringPlan(goal="Old plan", status="completed"))
        kg.add_plan(RefactoringPlan(goal="Active plan", status="in_progress"))

        active = kg.get_active_plan()
        assert active is not None
        assert active.goal == "Active plan"

    def test_persistence(self):
        """Test saving and loading knowledge graph."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "kg.json"

            # Create and populate graph
            kg1 = KnowledgeGraph(str(path))
            kg1.add_entity(CodeEntity(path="a.py", entity_type="file", name="a", language="python"))
            kg1.add_decision(Decision(agent="test", action_type="test", description="d", rationale="r"))
            kg1.add_learning(Learning(category="test", content="c", source="s"))
            kg1.add_plan(RefactoringPlan(goal="Test"))

            # Load in new instance
            kg2 = KnowledgeGraph(str(path))
            assert kg2.entity_count == 1
            assert len(kg2.all_decisions) == 1
            assert len(kg2.all_learnings) == 1
            assert len(kg2.all_plans) == 1

    def test_summary(self):
        """Test summary generation."""
        kg = KnowledgeGraph()
        kg.add_entity(CodeEntity(path="a.py", entity_type="file", name="a", language="python"))
        kg.add_entity(CodeEntity(
            path="b.py", entity_type="class", name="B", language="python",
            smells=["god_class"]
        ))

        summary = kg.summary()
        assert summary["total_entities"] == 2
        assert summary["entities_with_smells"] == 1
        assert "file" in summary["entity_types"]
        assert "class" in summary["entity_types"]
