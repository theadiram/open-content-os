"""Tool/provider registry and permissioned toolbox runtime."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

from .contracts import StageSpec
from .evidence import EvidenceStore
from .providers import (
    CapabilityAvailability,
    ProviderCallResult,
    ProviderStatus,
    TranscriptProviderClient,
    WebFetchProviderClient,
    WebSearchProviderClient,
    YouTubeProviderClient,
)
from .providers.base import BaseProviderClient


DEFAULT_ROLE_CAPABILITY_POLICY = {
    "research_ideation_agent": (
        "youtube.search_videos",
        "youtube.get_video",
        "youtube.get_videos",
        "youtube.get_channel",
        "youtube.get_channel_uploads",
        "youtube.get_comments",
        "transcript.get_video_transcript",
        "web_search.search",
        "web_fetch.fetch_url",
        "web_fetch.fetch_urls",
    ),
    "validation_agent": tuple(),
    "packaging_agent": tuple(),
    "draft_direction_agent": tuple(),
    "final_production_agent": tuple(),
}


def resolve_stage_capabilities(stage: StageSpec) -> Sequence[str]:
    """Return explicit stage capabilities or fall back to role defaults."""

    if stage.allowed_capabilities:
        return tuple(stage.allowed_capabilities)
    return tuple(DEFAULT_ROLE_CAPABILITY_POLICY.get(stage.agent_role, tuple()))


@dataclass
class ToolBox:
    """Permissioned tool access for one worker stage run."""

    registry: "ProviderRegistry"
    evidence_store: EvidenceStore
    item_id: str
    stage_name: str
    worker_role: str
    allowed_capabilities: Sequence[str]

    def invoke(self, capability_name: str, payload: Mapping[str, object]) -> ProviderCallResult:
        if capability_name not in self.allowed_capabilities:
            raise PermissionError(
                "Worker '{0}' is not allowed to use capability '{1}'.".format(
                    self.worker_role,
                    capability_name,
                )
            )
        result = self.registry.invoke(capability_name, payload)
        evidence = self.evidence_store.record_result(
            item_id=self.item_id,
            stage_name=self.stage_name,
            worker_role=self.worker_role,
            result=result,
        )
        return ProviderCallResult(
            ok=result.ok,
            provider=result.provider,
            capability=result.capability,
            input_payload=result.input_payload,
            output_payload=result.output_payload,
            source_urls=result.source_urls,
            fetched_at=result.fetched_at,
            error_code=result.error_code,
            error_message=result.error_message,
            evidence_path=str(evidence.path),
        )


@dataclass
class ProviderRegistry:
    """Registry of provider clients and their callable capabilities."""

    clients: Mapping[str, BaseProviderClient]
    capability_index: Mapping[str, str]

    @classmethod
    def build_default(cls, env: Optional[Mapping[str, str]] = None) -> "ProviderRegistry":
        effective_env = dict(env or os.environ)
        clients = {
            "youtube": YouTubeProviderClient(env=effective_env),
            "transcript": TranscriptProviderClient(env=effective_env),
            "web_search": WebSearchProviderClient(env=effective_env),
            "web_fetch": WebFetchProviderClient(env=effective_env),
        }
        capability_index = {}
        for provider_name, client in clients.items():
            for capability in client.list_capabilities():
                capability_index[capability.name] = provider_name
        return cls(clients=clients, capability_index=capability_index)

    def list_providers(self) -> Sequence[ProviderStatus]:
        return tuple(self.clients[key].status() for key in sorted(self.clients))

    def list_capabilities(self) -> Sequence[CapabilityAvailability]:
        availabilities = []
        for capability_name in sorted(self.capability_index):
            client = self.clients[self.capability_index[capability_name]]
            availabilities.append(client.capability_availability(capability_name))
        return tuple(availabilities)

    def invoke(self, capability_name: str, payload: Mapping[str, object]) -> ProviderCallResult:
        client = self.require_provider_for_capability(capability_name)
        return client.call(capability_name, payload)

    def require_provider_for_capability(self, capability_name: str) -> BaseProviderClient:
        if capability_name not in self.capability_index:
            raise KeyError("Unknown capability '{0}'.".format(capability_name))
        provider_name = self.capability_index[capability_name]
        return self.clients[provider_name]

    def build_toolbox(
        self,
        evidence_store: EvidenceStore,
        item_id: str,
        stage_name: str,
        worker_role: str,
        allowed_capabilities: Sequence[str],
    ) -> ToolBox:
        return ToolBox(
            registry=self,
            evidence_store=evidence_store,
            item_id=item_id,
            stage_name=stage_name,
            worker_role=worker_role,
            allowed_capabilities=tuple(allowed_capabilities),
        )
