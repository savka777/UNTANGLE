"""Knowledge graph manager for UNTANGLE's persistent memory."""

import json
from pathlib import Path
from typing import Any

from src.knowledge.models import CodeEntity, Decision, Learning, RefactoringPlan


class KnowledgeGraph:
    """In-memory knowledge graph with JSON persistence.

    Stores code entities, decisions, learnings, and refactoring plans.
    Supports queries by type, relationships, smells, and status.
    """

    def __init__(self, storage_path: str | None = None) -> None:
        self._entities: dict[str, CodeEntity] = {}
        self._decisions: list[Decision] = []
        self._learnings: list[Learning] = []
        self._plans: dict[str, RefactoringPlan] = {}
        self._storage_path = Path(storage_path) if storage_path else None

        if self._storage_path and self._storage_path.exists():
            self._load()

    # --- Entity operations ---

    def add_entity(self, entity: CodeEntity) -> CodeEntity:
        self._entities[entity.id] = entity
        self._auto_save()
        return entity

    def get_entity(self, entity_id: str) -> CodeEntity | None:
        return self._entities.get(entity_id)

    def get_entity_by_path(self, path: str) -> CodeEntity | None:
        for entity in self._entities.values():
            if entity.path == path:
                return entity
        return None

    def get_entities_by_type(
        self, entity_type: str
    ) -> list[CodeEntity]:
        return [e for e in self._entities.values() if e.entity_type == entity_type]

    def get_entities_with_smells(self) -> list[CodeEntity]:
        return [e for e in self._entities.values() if e.smells]

    def get_dependencies(self, entity_id: str) -> list[CodeEntity]:
        entity = self._entities.get(entity_id)
        if not entity:
            return []
        return [
            self._entities[dep_id]
            for dep_id in entity.dependencies
            if dep_id in self._entities
        ]

    def get_dependents(self, entity_id: str) -> list[CodeEntity]:
        entity = self._entities.get(entity_id)
        if not entity:
            return []
        return [
            self._entities[dep_id]
            for dep_id in entity.dependents
            if dep_id in self._entities
        ]

    def update_entity(self, entity_id: str, **updates: Any) -> CodeEntity | None:
        entity = self._entities.get(entity_id)
        if not entity:
            return None
        for key, value in updates.items():
            if hasattr(entity, key):
                setattr(entity, key, value)
        self._auto_save()
        return entity

    def remove_entity(self, entity_id: str) -> bool:
        if entity_id in self._entities:
            del self._entities[entity_id]
            self._auto_save()
            return True
        return False

    @property
    def entity_count(self) -> int:
        return len(self._entities)

    @property
    def all_entities(self) -> list[CodeEntity]:
        return list(self._entities.values())

    # --- Decision operations ---

    def add_decision(self, decision: Decision) -> Decision:
        self._decisions.append(decision)
        self._auto_save()
        return decision

    def get_recent_decisions(self, n: int = 10) -> list[Decision]:
        return sorted(self._decisions, key=lambda d: d.timestamp, reverse=True)[:n]

    def get_decisions_for_entity(self, entity_id: str) -> list[Decision]:
        return [d for d in self._decisions if entity_id in d.affected_entities]

    @property
    def all_decisions(self) -> list[Decision]:
        return list(self._decisions)

    # --- Learning operations ---

    def add_learning(self, learning: Learning) -> Learning:
        self._learnings.append(learning)
        self._auto_save()
        return learning

    def get_learnings_by_category(self, category: str) -> list[Learning]:
        return [l for l in self._learnings if l.category == category]

    def get_learnings_for_entity(self, entity_id: str) -> list[Learning]:
        return [l for l in self._learnings if entity_id in l.related_entities]

    @property
    def all_learnings(self) -> list[Learning]:
        return list(self._learnings)

    # --- Plan operations ---

    def add_plan(self, plan: RefactoringPlan) -> RefactoringPlan:
        self._plans[plan.id] = plan
        self._auto_save()
        return plan

    def get_plan(self, plan_id: str) -> RefactoringPlan | None:
        return self._plans.get(plan_id)

    def get_active_plan(self) -> RefactoringPlan | None:
        for plan in self._plans.values():
            if plan.status in ("approved", "in_progress"):
                return plan
        return None

    @property
    def all_plans(self) -> list[RefactoringPlan]:
        return list(self._plans.values())

    # --- Serialization ---

    def to_dict(self) -> dict[str, Any]:
        return {
            "entities": {eid: e.model_dump(mode="json") for eid, e in self._entities.items()},
            "decisions": [d.model_dump(mode="json") for d in self._decisions],
            "learnings": [l.model_dump(mode="json") for l in self._learnings],
            "plans": {pid: p.model_dump(mode="json") for pid, p in self._plans.items()},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], storage_path: str | None = None) -> "KnowledgeGraph":
        graph = cls(storage_path=None)  # Don't load from file
        graph._storage_path = Path(storage_path) if storage_path else None

        for eid, edata in data.get("entities", {}).items():
            graph._entities[eid] = CodeEntity.model_validate(edata)

        for ddata in data.get("decisions", []):
            graph._decisions.append(Decision.model_validate(ddata))

        for ldata in data.get("learnings", []):
            graph._learnings.append(Learning.model_validate(ldata))

        for pid, pdata in data.get("plans", {}).items():
            graph._plans[pid] = RefactoringPlan.model_validate(pdata)

        return graph

    def save(self, path: str | None = None) -> None:
        target = Path(path) if path else self._storage_path
        if not target:
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w") as f:
            json.dump(self.to_dict(), f, indent=2, default=str)

    def _load(self) -> None:
        if not self._storage_path or not self._storage_path.exists():
            return
        with open(self._storage_path) as f:
            data = json.load(f)
        loaded = KnowledgeGraph.from_dict(data)
        self._entities = loaded._entities
        self._decisions = loaded._decisions
        self._learnings = loaded._learnings
        self._plans = loaded._plans

    def _auto_save(self) -> None:
        if self._storage_path:
            self.save()

    # --- Summary ---

    def summary(self) -> dict[str, Any]:
        """Return a summary of the knowledge graph contents."""
        entity_types: dict[str, int] = {}
        for e in self._entities.values():
            entity_types[e.entity_type] = entity_types.get(e.entity_type, 0) + 1

        smelly_count = len(self.get_entities_with_smells())

        return {
            "total_entities": self.entity_count,
            "entity_types": entity_types,
            "entities_with_smells": smelly_count,
            "total_decisions": len(self._decisions),
            "total_learnings": len(self._learnings),
            "total_plans": len(self._plans),
            "active_plan": self.get_active_plan() is not None,
        }
