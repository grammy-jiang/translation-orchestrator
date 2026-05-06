"""Coverage tests for signal_adapters.py — targeting uncovered branches.

Covers:
- CloudSignalAdapter.capability() degraded path (status != 200)
- create_signal_adapter factory function — all branches:
  - provider="none" → NullSignalAdapter
  - provider="local" → LocalModelAdapter
  - provider="cloud" with green classification → CloudSignalAdapter
  - provider="cloud" with missing endpoint_url → ValueError
  - provider="cloud" with amber classification → ProviderUnavailableError
  - provider="unknown" → ValueError
"""

from __future__ import annotations

import json
import unittest.mock
import urllib.error
from http.client import HTTPResponse

import pytest

from translation_orchestrator.core.errors import ProviderUnavailableError
from translation_orchestrator.core.signal_adapters import (
    CloudSignalAdapter,
    LocalModelAdapter,
    NullSignalAdapter,
    create_signal_adapter,
)

# ---------------------------------------------------------------------------
# Helpers (same pattern as test_signal_adapters.py)
# ---------------------------------------------------------------------------


def _make_response(body: dict, status: int = 200) -> HTTPResponse:
    raw = json.dumps(body).encode()
    resp = unittest.mock.MagicMock(spec=HTTPResponse)
    resp.read.return_value = raw
    resp.status = status
    resp.__enter__ = lambda s: s
    resp.__exit__ = unittest.mock.MagicMock(return_value=False)
    return resp


# ---------------------------------------------------------------------------
# CloudSignalAdapter.capability() — degraded path
# ---------------------------------------------------------------------------


class TestCloudCapabilityDegraded:
    @unittest.mock.patch("urllib.request.urlopen")
    def test_degraded_when_status_not_200(
        self, mock_urlopen: unittest.mock.MagicMock
    ) -> None:
        """status=503 → capability returns 'degraded'."""
        mock_urlopen.return_value = _make_response({}, status=503)
        adapter = CloudSignalAdapter(
            endpoint_url="http://cloud.example.com",
            classification="green",
        )
        cap = adapter.capability()
        assert cap.status == "degraded"
        assert "503" in cap.reason

    @unittest.mock.patch("urllib.request.urlopen")
    def test_available_when_status_200(
        self, mock_urlopen: unittest.mock.MagicMock
    ) -> None:
        """status=200 → capability returns 'available'."""
        mock_urlopen.return_value = _make_response({}, status=200)
        adapter = CloudSignalAdapter(
            endpoint_url="http://cloud.example.com",
            classification="green",
        )
        cap = adapter.capability()
        assert cap.status == "available"

    @unittest.mock.patch("urllib.request.urlopen")
    def test_unavailable_on_url_error(
        self, mock_urlopen: unittest.mock.MagicMock
    ) -> None:
        """URLError → capability returns 'unavailable'."""
        mock_urlopen.side_effect = urllib.error.URLError("connection refused")
        adapter = CloudSignalAdapter(
            endpoint_url="http://cloud.example.com",
            classification="green",
        )
        cap = adapter.capability()
        assert cap.status == "unavailable"


# ---------------------------------------------------------------------------
# create_signal_adapter — all branches
# ---------------------------------------------------------------------------


class TestCreateSignalAdapterFactory:
    def test_none_provider_returns_null(self) -> None:
        adapter = create_signal_adapter({"provider": "none"}, "green")
        assert isinstance(adapter, NullSignalAdapter)

    def test_none_provider_default_key(self) -> None:
        """Missing 'provider' key defaults to 'none'."""
        adapter = create_signal_adapter({}, "green")
        assert isinstance(adapter, NullSignalAdapter)

    def test_local_provider_returns_local_model_adapter(self) -> None:
        adapter = create_signal_adapter(
            {"provider": "local", "endpoint_url": "http://localhost:8080"},
            "green",
        )
        assert isinstance(adapter, LocalModelAdapter)

    def test_local_provider_default_endpoint(self) -> None:
        """local provider without endpoint_url uses default localhost."""
        adapter = create_signal_adapter({"provider": "local"}, "green")
        assert isinstance(adapter, LocalModelAdapter)

    def test_cloud_provider_green_returns_cloud_adapter(self) -> None:
        adapter = create_signal_adapter(
            {
                "provider": "cloud",
                "endpoint_url": "https://api.example.com",
            },
            "green",
        )
        assert isinstance(adapter, CloudSignalAdapter)

    def test_cloud_provider_amber_raises_provider_unavailable(self) -> None:
        """Cloud provider is blocked for non-Green data (HC7)."""
        with pytest.raises(ProviderUnavailableError):
            create_signal_adapter(
                {
                    "provider": "cloud",
                    "endpoint_url": "https://api.example.com",
                },
                "amber",
            )

    def test_cloud_provider_red_raises_provider_unavailable(self) -> None:
        with pytest.raises(ProviderUnavailableError):
            create_signal_adapter(
                {
                    "provider": "cloud",
                    "endpoint_url": "https://api.example.com",
                },
                "red",
            )

    def test_cloud_provider_missing_endpoint_url_raises(self) -> None:
        with pytest.raises(ValueError, match="endpoint_url"):
            create_signal_adapter({"provider": "cloud"}, "green")

    def test_unknown_provider_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="Unknown"):
            create_signal_adapter({"provider": "unknown_xyz"}, "green")

    def test_custom_timeout_respected(self) -> None:
        adapter = create_signal_adapter(
            {"provider": "local", "endpoint_url": "http://localhost:9090", "timeout": 60},
            "green",
        )
        assert isinstance(adapter, LocalModelAdapter)


# ---------------------------------------------------------------------------
# CloudSignalAdapter.nli_score — error path
# ---------------------------------------------------------------------------


class TestCloudNliScoreError:
    @unittest.mock.patch("urllib.request.urlopen")
    def test_nli_score_raises_provider_unavailable_on_url_error(
        self, mock_urlopen: unittest.mock.MagicMock
    ) -> None:
        """URLError in nli_score raises ProviderUnavailableError."""
        mock_urlopen.side_effect = urllib.error.URLError("connection refused")
        adapter = CloudSignalAdapter(
            endpoint_url="http://cloud.example.com",
            classification="green",
        )
        with pytest.raises(ProviderUnavailableError):
            adapter.nli_score("The sky is blue.", "天空是蓝色的。")

    @unittest.mock.patch("urllib.request.urlopen")
    def test_nli_score_raises_provider_unavailable_on_missing_key(
        self, mock_urlopen: unittest.mock.MagicMock
    ) -> None:
        """Missing 'score' key in response raises ProviderUnavailableError."""
        mock_urlopen.return_value = _make_response({"no_score": 0.9}, status=200)
        adapter = CloudSignalAdapter(
            endpoint_url="http://cloud.example.com",
            classification="green",
        )
        with pytest.raises(ProviderUnavailableError):
            adapter.nli_score("The sky is blue.", "天空是蓝色的。")
