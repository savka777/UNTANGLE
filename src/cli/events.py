"""Event bus for dashboard pub/sub."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable


class EventType(Enum):
    LLM_CALL = "llm_call"
    TOOL_CALL = "tool_call"
    DECISION = "decision"
    PHASE_CHANGE = "phase_change"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    BUDGET_ALERT = "budget_alert"
    STEP_UPDATE = "step_update"
    CYCLE_UPDATE = "cycle_update"
    FILE_READ = "file_read"
    FILE_WRITE = "file_write"
    # New event types for full narrative observability
    LLM_REASONING = "llm_reasoning"  # Full LLM thinking/reasoning
    ITERATION_UPDATE = "iteration_update"  # Tool loop iteration status


@dataclass
class DashboardEvent:
    type: EventType
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    data: dict[str, Any] = field(default_factory=dict)


class EventBus:
    """Singleton event bus for routing events to the dashboard."""

    _instance: EventBus | None = None
    _subscribers: list[Callable[[DashboardEvent], None]]

    def __new__(cls) -> EventBus:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._subscribers = []
        return cls._instance

    def subscribe(self, callback: Callable[[DashboardEvent], None]) -> None:
        self._subscribers.append(callback)

    def unsubscribe(self, callback: Callable[[DashboardEvent], None]) -> None:
        self._subscribers = [s for s in self._subscribers if s is not callback]

    def publish(self, event: DashboardEvent) -> None:
        for subscriber in self._subscribers:
            subscriber(event)

    @property
    def has_subscribers(self) -> bool:
        return len(self._subscribers) > 0
