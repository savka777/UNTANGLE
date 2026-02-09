"""Unit tests for BudgetTracker."""

import pytest

from src.checkpoint.budget import BudgetTracker


class TestBudgetTracker:
    """Tests for BudgetTracker."""

    def test_create_tracker(self):
        """Test creating a budget tracker."""
        tracker = BudgetTracker(max_cost_usd=10.0)
        assert tracker.max_cost_usd == 10.0
        assert tracker.total_cost_usd == 0.0
        assert tracker.total_tokens == 0

    def test_record_usage(self):
        """Test recording token usage."""
        tracker = BudgetTracker(max_cost_usd=10.0)
        tracker.record_usage(
            tokens_in=1000,
            tokens_out=500,
            cost=0.05,
            agent="test_agent",
        )

        assert tracker.total_tokens == 1500
        assert tracker.total_cost_usd == 0.05
        assert "test_agent" in tracker.agent_usage

    def test_can_afford(self):
        """Test checking if we can afford more tokens."""
        tracker = BudgetTracker(max_cost_usd=1.0, max_tokens=10000)

        # Should be able to afford small amount
        assert tracker.can_afford(estimated_cost=0.1) is True

        # Record usage near limit
        tracker.record_usage(tokens_in=8000, tokens_out=1000, cost=0.9, agent="test")

        # Should not be able to afford more
        assert tracker.can_afford(estimated_cost=0.5) is False
        assert tracker.can_afford(estimated_tokens=2000) is False

    def test_cost_remaining(self):
        """Test remaining budget calculation."""
        tracker = BudgetTracker(max_cost_usd=10.0)
        assert tracker.cost_remaining == 10.0

        tracker.record_usage(tokens_in=1000, tokens_out=500, cost=2.5, agent="test")
        assert tracker.cost_remaining == 7.5

    def test_usage_percentage(self):
        """Test usage percentage calculation."""
        tracker = BudgetTracker(max_cost_usd=10.0)
        assert tracker.cost_usage_pct == 0.0

        tracker.record_usage(tokens_in=1000, tokens_out=500, cost=5.0, agent="test")
        assert tracker.cost_usage_pct == 50.0

    def test_multiple_agents(self):
        """Test tracking multiple agents."""
        tracker = BudgetTracker(max_cost_usd=10.0)

        tracker.record_usage(tokens_in=1000, tokens_out=500, cost=0.1, agent="agent1")
        tracker.record_usage(tokens_in=2000, tokens_out=1000, cost=0.2, agent="agent2")
        tracker.record_usage(tokens_in=500, tokens_out=250, cost=0.05, agent="agent1")

        assert len(tracker.agent_usage) == 2
        assert "agent1" in tracker.agent_usage
        assert "agent2" in tracker.agent_usage
        assert tracker.agent_usage["agent1"]["calls"] == 2
        assert tracker.agent_usage["agent2"]["calls"] == 1

    def test_to_dict(self):
        """Test serialization."""
        tracker = BudgetTracker(max_cost_usd=10.0)
        tracker.record_usage(tokens_in=1000, tokens_out=500, cost=0.1, agent="test")

        data = tracker.to_dict()
        assert data["max_cost_usd"] == 10.0
        assert data["total_cost_usd"] == 0.1
        assert data["total_tokens_in"] == 1000
        assert data["total_tokens_out"] == 500

    def test_from_dict(self):
        """Test deserialization."""
        data = {
            "max_cost_usd": 10.0,
            "max_tokens": 1000000,
            "total_tokens_in": 5000,
            "total_tokens_out": 2500,
            "total_cost_usd": 1.5,
            "call_count": 3,
            "agent_usage": {"test": {"calls": 3, "tokens_in": 5000, "tokens_out": 2500, "cost": 1.5}},
        }

        tracker = BudgetTracker.from_dict(data)
        assert tracker.max_cost_usd == 10.0
        assert tracker.total_tokens == 7500
        assert tracker.total_cost_usd == 1.5
        assert tracker.call_count == 3

    def test_estimate_cost(self):
        """Test cost estimation."""
        tracker = BudgetTracker()

        cost = tracker.estimate_cost(tokens_in=1000000, tokens_out=500000, model="gemini-3-pro-preview")
        # Input: 1M * $2.00/1M = $2.00
        # Output: 0.5M * $12.00/1M = $6.00
        # Total: $8.00
        assert abs(cost - 8.00) < 0.01

    def test_zero_limit(self):
        """Test with zero budget limit."""
        tracker = BudgetTracker(max_cost_usd=0.0)
        assert tracker.can_afford(estimated_cost=0.01) is False
