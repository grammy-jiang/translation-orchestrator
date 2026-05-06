"""Custom exceptions for translation-orchestrator core."""

from __future__ import annotations


class ProviderUnavailableError(Exception):
    """Raised when a requested provider is not registered or cannot operate.

    Replaces NotImplementedError as the signal for missing runtime bindings.
    """

    def __init__(self, provider_name: str, capability: str, remediation: str) -> None:
        self.provider_name = provider_name
        self.capability = capability
        self.remediation = remediation
        super().__init__(
            f"Provider '{provider_name}' unavailable for capability '{capability}'. "
            f"Remediation: {remediation}"
        )
