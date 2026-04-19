"""Base provider contracts for external tools and capabilities."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Mapping, Optional, Sequence


@dataclass(frozen=True)
class CapabilityDefinition:
    """One callable capability exposed by a provider."""

    name: str
    provider: str
    description: str
    required_env_vars: Sequence[str] = field(default_factory=tuple)
    optional_env_vars: Sequence[str] = field(default_factory=tuple)


@dataclass(frozen=True)
class ProviderDefinition:
    """One external provider family."""

    name: str
    description: str
    required_env_vars: Sequence[str] = field(default_factory=tuple)
    optional_env_vars: Sequence[str] = field(default_factory=tuple)
    capabilities: Mapping[str, CapabilityDefinition] = field(default_factory=dict)


@dataclass(frozen=True)
class ProviderStatus:
    """Configuration state for one provider."""

    provider: str
    description: str
    configured: bool
    missing_env_vars: Sequence[str] = field(default_factory=tuple)
    capability_names: Sequence[str] = field(default_factory=tuple)

    def render_line(self) -> str:
        state = "configured" if self.configured else "missing config"
        suffix = ""
        if self.missing_env_vars:
            suffix = " (set: {0})".format(", ".join(self.missing_env_vars))
        return "{0}: {1} [{2}]{3}".format(self.provider, self.description, state, suffix)


@dataclass(frozen=True)
class CapabilityAvailability:
    """Availability summary for one capability."""

    name: str
    provider: str
    description: str
    configured: bool
    missing_env_vars: Sequence[str] = field(default_factory=tuple)

    def render_line(self) -> str:
        state = "configured" if self.configured else "missing config"
        suffix = ""
        if self.missing_env_vars:
            suffix = " (set: {0})".format(", ".join(self.missing_env_vars))
        return "{0}: {1} [{2}]{3}".format(self.name, self.description, state, suffix)


@dataclass(frozen=True)
class ProviderCallResult:
    """Normalized result of invoking one provider capability."""

    ok: bool
    provider: str
    capability: str
    input_payload: Mapping[str, object]
    output_payload: Mapping[str, object] = field(default_factory=dict)
    source_urls: Sequence[str] = field(default_factory=tuple)
    fetched_at: str = ""
    error_code: str = ""
    error_message: str = ""
    evidence_path: Optional[str] = None


class BaseProviderClient:
    """Stub-first provider client that later adapters can subclass."""

    def __init__(
        self,
        definition: ProviderDefinition,
        env: Optional[Mapping[str, str]] = None,
    ) -> None:
        self.definition = definition
        self.env = dict(env or os.environ)

    def list_capabilities(self) -> Sequence[CapabilityDefinition]:
        return [self.definition.capabilities[key] for key in sorted(self.definition.capabilities)]

    def status(self) -> ProviderStatus:
        missing = self._missing_env_vars()
        return ProviderStatus(
            provider=self.definition.name,
            description=self.definition.description,
            configured=not missing,
            missing_env_vars=tuple(missing),
            capability_names=tuple(sorted(self.definition.capabilities.keys())),
        )

    def capability_availability(self, capability_name: str) -> CapabilityAvailability:
        capability = self.require_capability(capability_name)
        missing = self._missing_env_vars() + [
            value for value in capability.required_env_vars if not self.env.get(value)
        ]
        deduped_missing = []
        for value in missing:
            if value not in deduped_missing:
                deduped_missing.append(value)
        return CapabilityAvailability(
            name=capability.name,
            provider=capability.provider,
            description=capability.description,
            configured=not deduped_missing,
            missing_env_vars=tuple(deduped_missing),
        )

    def require_capability(self, capability_name: str) -> CapabilityDefinition:
        if capability_name not in self.definition.capabilities:
            raise KeyError(
                "Provider '{0}' does not expose capability '{1}'.".format(
                    self.definition.name, capability_name
                )
            )
        return self.definition.capabilities[capability_name]

    def call(self, capability_name: str, payload: Mapping[str, object]) -> ProviderCallResult:
        """Return a structured stub result until a real adapter is implemented."""

        capability = self.require_capability(capability_name)
        availability = self.capability_availability(capability_name)
        fetched_at = datetime.now(timezone.utc).isoformat()
        if not availability.configured:
            return ProviderCallResult(
                ok=False,
                provider=self.definition.name,
                capability=capability_name,
                input_payload=dict(payload),
                fetched_at=fetched_at,
                error_code="missing_config",
                error_message=(
                    "Provider '{0}' is not configured. Set these env vars: {1}".format(
                        self.definition.name,
                        ", ".join(availability.missing_env_vars),
                    )
                ),
            )
        return ProviderCallResult(
            ok=False,
            provider=self.definition.name,
            capability=capability_name,
            input_payload=dict(payload),
            fetched_at=fetched_at,
            error_code="not_implemented",
            error_message=(
                "Capability '{0}' is scaffolded but not implemented yet. "
                "Add the live adapter in content_agent_framework/providers/{1}.py.".format(
                    capability_name,
                    self.definition.name,
                )
            ),
        )

    def _missing_env_vars(self) -> list[str]:
        return [value for value in self.definition.required_env_vars if not self.env.get(value)]
