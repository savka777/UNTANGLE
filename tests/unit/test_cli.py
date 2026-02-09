"""Unit tests for CLI commands."""

import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from typer.testing import CliRunner

from src.cli.main import app


runner = CliRunner()


class TestCliHelp:
    """Test CLI help and basic commands."""

    def test_help(self):
        """Test --help flag."""
        result = runner.invoke(app, ["--help"])
        assert result.exit_code == 0
        assert "Marathon AI agent" in result.stdout
        assert "init" in result.stdout
        assert "analyze" in result.stdout
        assert "plan" in result.stdout
        assert "run" in result.stdout
        assert "status" in result.stdout
        assert "report" in result.stdout

    def test_init_help(self):
        """Test init --help."""
        result = runner.invoke(app, ["init", "--help"])
        assert result.exit_code == 0
        assert "repository" in result.stdout.lower()

    def test_analyze_help(self):
        """Test analyze --help."""
        result = runner.invoke(app, ["analyze", "--help"])
        assert result.exit_code == 0

    def test_plan_help(self):
        """Test plan --help."""
        result = runner.invoke(app, ["plan", "--help"])
        assert result.exit_code == 0

    def test_run_help(self):
        """Test run --help."""
        result = runner.invoke(app, ["run", "--help"])
        assert result.exit_code == 0
        assert "autonomous" in result.stdout.lower() or "resume" in result.stdout.lower()

    def test_status_help(self):
        """Test status --help."""
        result = runner.invoke(app, ["status", "--help"])
        assert result.exit_code == 0

    def test_report_help(self):
        """Test report --help."""
        result = runner.invoke(app, ["report", "--help"])
        assert result.exit_code == 0
        assert "output" in result.stdout.lower()

    def test_batch_help(self):
        """Test batch --help."""
        result = runner.invoke(app, ["batch", "--help"])
        assert result.exit_code == 0
        assert "dataset" in result.stdout.lower()

    def test_reset_help(self):
        """Test reset --help."""
        result = runner.invoke(app, ["reset", "--help"])
        assert result.exit_code == 0


class TestCliNoWorkspace:
    """Test CLI commands when no workspace exists."""

    def test_analyze_no_workspace(self):
        """Test analyze fails gracefully without workspace."""
        with patch("src.cli.main.load_workspace_config", return_value=None):
            result = runner.invoke(app, ["analyze"])
            assert result.exit_code == 1
            assert "No workspace found" in result.stdout

    def test_plan_no_workspace(self):
        """Test plan fails gracefully without workspace."""
        with patch("src.cli.main.load_workspace_config", return_value=None):
            result = runner.invoke(app, ["plan"])
            assert result.exit_code == 1
            assert "No workspace found" in result.stdout

    def test_run_no_workspace(self):
        """Test run fails gracefully without workspace."""
        with patch("src.cli.main.load_workspace_config", return_value=None):
            result = runner.invoke(app, ["run"])
            assert result.exit_code == 1
            assert "No workspace found" in result.stdout

    def test_status_no_workspace(self):
        """Test status fails gracefully without workspace."""
        with patch("src.cli.main.load_workspace_config", return_value=None):
            result = runner.invoke(app, ["status"])
            assert result.exit_code == 1
            assert "No workspace found" in result.stdout

    def test_report_no_workspace(self):
        """Test report fails gracefully without workspace."""
        with patch("src.cli.main.load_workspace_config", return_value=None):
            result = runner.invoke(app, ["report"])
            assert result.exit_code == 1
            assert "No workspace found" in result.stdout


class TestCliBatch:
    """Test batch command."""

    def test_batch_missing_dataset(self):
        """Test batch fails with missing dataset file."""
        result = runner.invoke(app, ["batch", "nonexistent.yaml"])
        assert result.exit_code == 1
        assert "not found" in result.stdout.lower() or "error" in result.stdout.lower()


class TestCliInit:
    """Test init command."""

    def test_init_invalid_path(self):
        """Test init with invalid path."""
        result = runner.invoke(app, ["init", "/nonexistent/path/to/repo"])
        # Should fail because path doesn't exist and isn't a valid git URL
        assert result.exit_code == 1
