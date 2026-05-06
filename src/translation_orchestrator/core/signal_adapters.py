"""Model-backed signal adapters for back-translation and NLI.

Three concrete implementations of ``SignalProvider``:

- ``NullSignalAdapter``   — no external call; capability = "unavailable".
  Back-translation returns the input unchanged; NLI returns 1.0.
  This is the default when no endpoint is configured.  Downstream code
  treats sections processed with this adapter as escalated, not errored.

- ``LocalModelAdapter``   — HTTP calls to a local model service running on
  localhost.  No external egress; safe for Green and Amber data.

- ``CloudSignalAdapter``  — HTTP POST to a configured remote endpoint.
  Rejected at construction time unless ``classification == "green"``.

Provider selection helper
--------------------------

``create_signal_adapter(signal_config, classification)`` maps a ``job.json``
``signal_config`` block to the correct adapter and validates the
classification gate.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from translation_orchestrator.core.errors import ProviderUnavailableError
from translation_orchestrator.core.providers import CapabilityReport, SignalProvider

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# NullSignalAdapter
# ---------------------------------------------------------------------------


class NullSignalAdapter(SignalProvider):
    """No-op adapter; capability is always ``"unavailable"``.

    Returning the input unchanged from ``back_translate`` and returning
    ``1.0`` from ``nli_score`` means downstream code can still run but
    the gate will escalate the section because the signal is degraded.
    """

    def back_translate(self, text: str, source_lang: str, target_lang: str) -> str:
        logger.debug("NullSignalAdapter.back_translate: no-op")
        return text

    def nli_score(self, premise: str, hypothesis: str) -> float:
        logger.debug("NullSignalAdapter.nli_score: returning 1.0 (no-op)")
        return 1.0

    def capability(self) -> CapabilityReport:
        return CapabilityReport(
            status="unavailable",
            reason="No signal provider configured. Set signal_config.provider='local' "
            "or 'cloud' in job.json to enable back-translation and NLI scoring.",
        )


# ---------------------------------------------------------------------------
# LocalModelAdapter
# ---------------------------------------------------------------------------

_DEFAULT_TIMEOUT: float = 30.0


def _http_post(url: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    """HTTP POST ``payload`` as JSON to *url* and return the parsed response body."""
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())  # type: ignore[no-any-return]


class LocalModelAdapter(SignalProvider):
    """Signal provider backed by a local model service on ``localhost``.

    The service must expose two endpoints:

    - ``POST {endpoint_url}/back_translate``
      body: ``{"text": str, "source_lang": str, "target_lang": str}``
      response: ``{"result": str}``

    - ``POST {endpoint_url}/nli``
      body: ``{"premise": str, "hypothesis": str}``
      response: ``{"score": float}``

    A ``GET {endpoint_url}/health`` endpoint is used for the capability
    check.  A non-200 response or connection error downgrades capability to
    ``"degraded"`` or ``"unavailable"`` respectively.
    """

    def __init__(
        self,
        endpoint_url: str,
        timeout: float = _DEFAULT_TIMEOUT,
    ) -> None:
        # Strip trailing slash once at construction time.
        self._base = endpoint_url.rstrip("/")
        self._timeout = timeout

    def back_translate(self, text: str, source_lang: str, target_lang: str) -> str:
        url = f"{self._base}/back_translate"
        payload = {"text": text, "source_lang": source_lang, "target_lang": target_lang}
        try:
            response = _http_post(url, payload, self._timeout)
            return str(response["result"])
        except (urllib.error.URLError, KeyError, json.JSONDecodeError) as exc:
            logger.error("LocalModelAdapter.back_translate failed: %s", exc)
            raise ProviderUnavailableError(
                "local",
                "back_translate",
                f"Local model service at {self._base} is not responding. "
                "Ensure the service is running before starting the job.",
            ) from exc

    def nli_score(self, premise: str, hypothesis: str) -> float:
        url = f"{self._base}/nli"
        payload = {"premise": premise, "hypothesis": hypothesis}
        try:
            response = _http_post(url, payload, self._timeout)
            return float(response["score"])
        except (
            urllib.error.URLError,
            KeyError,
            json.JSONDecodeError,
            TypeError,
        ) as exc:
            logger.error("LocalModelAdapter.nli_score failed: %s", exc)
            raise ProviderUnavailableError(
                "local",
                "nli_score",
                f"Local model service at {self._base} is not responding. "
                "Ensure the service is running before starting the job.",
            ) from exc

    def capability(self) -> CapabilityReport:
        health_url = f"{self._base}/health"
        req = urllib.request.Request(health_url, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                if resp.status == 200:
                    return CapabilityReport(
                        status="available",
                        reason=f"Local model service at {self._base} is healthy.",
                    )
                return CapabilityReport(
                    status="degraded",
                    reason=f"Local model service at {self._base} returned HTTP {resp.status}.",
                )
        except urllib.error.URLError as exc:
            return CapabilityReport(
                status="unavailable",
                reason=f"Cannot reach local model service at {self._base}: {exc}",
            )


# ---------------------------------------------------------------------------
# CloudSignalAdapter
# ---------------------------------------------------------------------------

_ALLOWED_CLASSIFICATIONS: frozenset[str] = frozenset({"green"})


class CloudSignalAdapter(SignalProvider):
    """Signal provider backed by a remote cloud endpoint.

    Construction is refused for non-Green data classification to enforce
    the data-governance hard constraint HC7.

    The endpoint must expose the same API as ``LocalModelAdapter``.
    """

    def __init__(
        self,
        endpoint_url: str,
        classification: str,
        timeout: float = _DEFAULT_TIMEOUT,
    ) -> None:
        if classification not in _ALLOWED_CLASSIFICATIONS:
            raise ProviderUnavailableError(
                "cloud",
                "signal",
                f"CloudSignalAdapter requires classification='green' but received "
                f"'{classification}'. Use LocalModelAdapter for non-Green data.",
            )
        self._base = endpoint_url.rstrip("/")
        self._classification = classification
        self._timeout = timeout

    def back_translate(self, text: str, source_lang: str, target_lang: str) -> str:
        url = f"{self._base}/back_translate"
        payload = {"text": text, "source_lang": source_lang, "target_lang": target_lang}
        try:
            response = _http_post(url, payload, self._timeout)
            return str(response["result"])
        except (urllib.error.URLError, KeyError, json.JSONDecodeError) as exc:
            logger.error("CloudSignalAdapter.back_translate failed: %s", exc)
            raise ProviderUnavailableError(
                "cloud",
                "back_translate",
                f"Cloud signal endpoint at {self._base} is not responding.",
            ) from exc

    def nli_score(self, premise: str, hypothesis: str) -> float:
        url = f"{self._base}/nli"
        payload = {"premise": premise, "hypothesis": hypothesis}
        try:
            response = _http_post(url, payload, self._timeout)
            return float(response["score"])
        except (
            urllib.error.URLError,
            KeyError,
            json.JSONDecodeError,
            TypeError,
        ) as exc:
            logger.error("CloudSignalAdapter.nli_score failed: %s", exc)
            raise ProviderUnavailableError(
                "cloud",
                "nli_score",
                f"Cloud signal endpoint at {self._base} is not responding.",
            ) from exc

    def capability(self) -> CapabilityReport:
        health_url = f"{self._base}/health"
        req = urllib.request.Request(health_url, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                if resp.status == 200:
                    return CapabilityReport(
                        status="available",
                        reason=f"Cloud signal endpoint at {self._base} is healthy.",
                    )
                return CapabilityReport(
                    status="degraded",
                    reason=f"Cloud signal endpoint at {self._base} returned HTTP {resp.status}.",
                )
        except urllib.error.URLError as exc:
            return CapabilityReport(
                status="unavailable",
                reason=f"Cannot reach cloud signal endpoint at {self._base}: {exc}",
            )


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------


def create_signal_adapter(
    signal_config: dict[str, Any],
    classification: str,
) -> SignalProvider:
    """Instantiate the correct ``SignalProvider`` from a ``signal_config`` block.

    ``signal_config`` mirrors the ``signal_config`` property of ``job.json``::

        {"provider": "none" | "local" | "cloud", "endpoint_url": "...", "timeout": 30}

    Classification gate:
    - ``"cloud"`` is blocked unless ``classification == "green"``.
    - ``"none"`` and ``"local"`` are always permitted.

    Returns:
        A concrete ``SignalProvider`` instance.

    Raises:
        ProviderUnavailableError: If ``"cloud"`` is requested for non-Green data.
        ValueError: If ``provider`` is not one of the known values.
    """
    provider_name: str = signal_config.get("provider", "none")
    endpoint_url: str = signal_config.get("endpoint_url", "")
    timeout: float = float(signal_config.get("timeout", _DEFAULT_TIMEOUT))

    if provider_name == "none":
        return NullSignalAdapter()

    if provider_name == "local":
        if not endpoint_url:
            endpoint_url = "http://localhost:8080"
        return LocalModelAdapter(endpoint_url=endpoint_url, timeout=timeout)

    if provider_name == "cloud":
        if not endpoint_url:
            raise ValueError(
                "signal_config.endpoint_url is required when provider='cloud'"
            )
        return CloudSignalAdapter(
            endpoint_url=endpoint_url,
            classification=classification,
            timeout=timeout,
        )

    raise ValueError(
        f"Unknown signal_config.provider value '{provider_name}'. "
        "Expected one of: none, local, cloud."
    )
