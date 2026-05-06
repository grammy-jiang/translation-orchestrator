"""Integration tests for signal adapters (Phase 3)."""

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
# Helpers
# ---------------------------------------------------------------------------


def _make_response(body: dict, status: int = 200) -> HTTPResponse:
    """Build a minimal fake HTTPResponse that urlopen would return."""
    raw = json.dumps(body).encode()
    resp = unittest.mock.MagicMock(spec=HTTPResponse)
    resp.read.return_value = raw
    resp.status = status
    resp.__enter__ = lambda s: s
    resp.__exit__ = unittest.mock.MagicMock(return_value=False)
    return resp


# ---------------------------------------------------------------------------
# NullSignalAdapter
# ---------------------------------------------------------------------------


class TestNullSignalAdapter:
    def setup_method(self) -> None:
        self.adapter = NullSignalAdapter()

    def test_capability_unavailable(self) -> None:
        cap = self.adapter.capability()
        assert cap.status == "unavailable"

    def test_back_translate_returns_input(self) -> None:
        text = "The model does not converge."
        result = self.adapter.back_translate(text, "en", "zh")
        assert result == text

    def test_nli_score_returns_one(self) -> None:
        score = self.adapter.nli_score("A implies B.", "B is true.")
        assert score == 1.0

    def test_capability_reason_non_empty(self) -> None:
        assert self.adapter.capability().reason != ""


# ---------------------------------------------------------------------------
# LocalModelAdapter
# ---------------------------------------------------------------------------


class TestLocalModelAdapter:
    BASE = "http://localhost:8080"

    def setup_method(self) -> None:
        self.adapter = LocalModelAdapter(endpoint_url=self.BASE, timeout=5.0)

    @unittest.mock.patch("urllib.request.urlopen")
    def test_back_translate_success(
        self, mock_urlopen: unittest.mock.MagicMock
    ) -> None:
        mock_urlopen.return_value = _make_response({"result": "模型不收敛。"})
        result = self.adapter.back_translate("The model does not converge.", "en", "zh")
        assert result == "模型不收敛。"

    @unittest.mock.patch("urllib.request.urlopen")
    def test_nli_score_success(self, mock_urlopen: unittest.mock.MagicMock) -> None:
        mock_urlopen.return_value = _make_response({"score": 0.87})
        score = self.adapter.nli_score("A implies B.", "B is true.")
        assert abs(score - 0.87) < 1e-9

    @unittest.mock.patch("urllib.request.urlopen")
    def test_back_translate_url_error_raises_provider_unavailable(
        self, mock_urlopen: unittest.mock.MagicMock
    ) -> None:
        mock_urlopen.side_effect = urllib.error.URLError("connection refused")
        with pytest.raises(ProviderUnavailableError):
            self.adapter.back_translate("text", "en", "zh")

    @unittest.mock.patch("urllib.request.urlopen")
    def test_nli_score_url_error_raises_provider_unavailable(
        self, mock_urlopen: unittest.mock.MagicMock
    ) -> None:
        mock_urlopen.side_effect = urllib.error.URLError("connection refused")
        with pytest.raises(ProviderUnavailableError):
            self.adapter.nli_score("premise", "hypothesis")

    @unittest.mock.patch("urllib.request.urlopen")
    def test_capability_healthy(self, mock_urlopen: unittest.mock.MagicMock) -> None:
        mock_urlopen.return_value = _make_response({}, status=200)
        cap = self.adapter.capability()
        assert cap.status == "available"

    @unittest.mock.patch("urllib.request.urlopen")
    def test_capability_degraded_on_non_200(
        self, mock_urlopen: unittest.mock.MagicMock
    ) -> None:
        mock_urlopen.return_value = _make_response({}, status=503)
        cap = self.adapter.capability()
        assert cap.status == "degraded"

    @unittest.mock.patch("urllib.request.urlopen")
    def test_capability_unavailable_on_connection_error(
        self, mock_urlopen: unittest.mock.MagicMock
    ) -> None:
        mock_urlopen.side_effect = urllib.error.URLError("no route to host")
        cap = self.adapter.capability()
        assert cap.status == "unavailable"


# ---------------------------------------------------------------------------
# CloudSignalAdapter
# ---------------------------------------------------------------------------


class TestCloudSignalAdapter:
    BASE = "https://api.example.com/signals"

    def test_green_classification_allowed(self) -> None:
        adapter = CloudSignalAdapter(
            endpoint_url=self.BASE, classification="green", timeout=5.0
        )
        assert isinstance(adapter, CloudSignalAdapter)

    def test_amber_classification_blocked(self) -> None:
        with pytest.raises(ProviderUnavailableError) as exc_info:
            CloudSignalAdapter(
                endpoint_url=self.BASE, classification="amber", timeout=5.0
            )
        assert "green" in str(exc_info.value).lower()

    def test_red_classification_blocked(self) -> None:
        with pytest.raises(ProviderUnavailableError):
            CloudSignalAdapter(
                endpoint_url=self.BASE, classification="red", timeout=5.0
            )

    @unittest.mock.patch("urllib.request.urlopen")
    def test_back_translate_success(
        self, mock_urlopen: unittest.mock.MagicMock
    ) -> None:
        adapter = CloudSignalAdapter(
            endpoint_url=self.BASE, classification="green", timeout=5.0
        )
        mock_urlopen.return_value = _make_response({"result": "translated"})
        result = adapter.back_translate("text", "en", "zh")
        assert result == "translated"

    @unittest.mock.patch("urllib.request.urlopen")
    def test_nli_score_success(self, mock_urlopen: unittest.mock.MagicMock) -> None:
        adapter = CloudSignalAdapter(
            endpoint_url=self.BASE, classification="green", timeout=5.0
        )
        mock_urlopen.return_value = _make_response({"score": 0.95})
        score = adapter.nli_score("A", "B")
        assert abs(score - 0.95) < 1e-9

    @unittest.mock.patch("urllib.request.urlopen")
    def test_url_error_raises_provider_unavailable(
        self, mock_urlopen: unittest.mock.MagicMock
    ) -> None:
        adapter = CloudSignalAdapter(
            endpoint_url=self.BASE, classification="green", timeout=5.0
        )
        mock_urlopen.side_effect = urllib.error.URLError("timeout")
        with pytest.raises(ProviderUnavailableError):
            adapter.back_translate("text", "en", "zh")


# ---------------------------------------------------------------------------
# create_signal_adapter factory
# ---------------------------------------------------------------------------


class TestCreateSignalAdapter:
    def test_none_returns_null_adapter(self) -> None:
        adapter = create_signal_adapter({"provider": "none"}, "green")
        assert isinstance(adapter, NullSignalAdapter)

    def test_default_returns_null_adapter(self) -> None:
        # provider key absent defaults to "none"
        adapter = create_signal_adapter({}, "green")
        assert isinstance(adapter, NullSignalAdapter)

    def test_local_returns_local_adapter(self) -> None:
        adapter = create_signal_adapter(
            {"provider": "local", "endpoint_url": "http://localhost:9000"}, "amber"
        )
        assert isinstance(adapter, LocalModelAdapter)

    def test_local_default_endpoint(self) -> None:
        adapter = create_signal_adapter({"provider": "local"}, "green")
        assert isinstance(adapter, LocalModelAdapter)

    def test_cloud_green_returns_cloud_adapter(self) -> None:
        adapter = create_signal_adapter(
            {"provider": "cloud", "endpoint_url": "https://api.example.com/s"},
            "green",
        )
        assert isinstance(adapter, CloudSignalAdapter)

    def test_cloud_amber_raises(self) -> None:
        with pytest.raises(ProviderUnavailableError):
            create_signal_adapter(
                {"provider": "cloud", "endpoint_url": "https://api.example.com/s"},
                "amber",
            )

    def test_cloud_missing_endpoint_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="endpoint_url"):
            create_signal_adapter({"provider": "cloud"}, "green")

    def test_unknown_provider_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="Unknown"):
            create_signal_adapter({"provider": "openai-direct"}, "green")

    def test_null_amber_data_allowed(self) -> None:
        # NullSignalAdapter never touches data, so Amber is fine
        adapter = create_signal_adapter({"provider": "none"}, "amber")
        assert isinstance(adapter, NullSignalAdapter)
