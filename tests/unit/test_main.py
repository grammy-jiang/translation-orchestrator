"""Tests for translation_orchestrator.__main__ entry point."""

from __future__ import annotations

import runpy
import subprocess
import sys
from unittest.mock import patch


class TestMainEntryPoint:
    def test_module_invokable_with_version(self) -> None:
        """python -m translation_orchestrator --version returns exit 0."""
        result = subprocess.run(
            [sys.executable, "-m", "translation_orchestrator", "--version"],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        assert "translation-orchestrator" in result.stdout

    def test_module_invokable_with_help(self) -> None:
        """python -m translation_orchestrator --help returns exit 0."""
        result = subprocess.run(
            [sys.executable, "-m", "translation_orchestrator", "--help"],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        assert "Usage" in result.stdout or "usage" in result.stdout

    def test_module_invokable_domains(self) -> None:
        """python -m translation_orchestrator domains returns exit 0."""
        result = subprocess.run(
            [sys.executable, "-m", "translation_orchestrator", "domains"],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        assert "academic" in result.stdout

    def test_main_invokes_app_via_runpy(self) -> None:
        """Exercises __main__.py in-process to ensure coverage counts."""
        with patch("translation_orchestrator.cli.app.app") as mock_app:
            runpy.run_module("translation_orchestrator.__main__", run_name="__main__")
            mock_app.assert_called_once()
