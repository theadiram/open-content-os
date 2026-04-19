"""Provider setup guidance for the CLI."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from .tooling import ProviderRegistry


PROVIDER_SETUP_NOTES = {
    "youtube": (
        "Use this for YouTube search, video metadata, channel metadata, uploads, and comments.",
        "Set OCF_YOUTUBE_PROVIDER=youtube_data_api_v3.",
        "Set OCF_YOUTUBE_API_KEY to your own YouTube Data API v3 key.",
        "Optional: OCF_YOUTUBE_API_BASE_URL and OCF_YOUTUBE_TIMEOUT_SECONDS.",
    ),
    "transcript": (
        "Use this for video transcript retrieval and normalization.",
        "Set OCF_TRANSCRIPT_PROVIDER to your chosen transcript vendor.",
        "Set OCF_TRANSCRIPT_API_KEY if your provider needs a key.",
        "See examples/provider_adapters/transcript_adapter_example.py.",
    ),
    "web_search": (
        "Use this for non-YouTube research context.",
        "Set OCF_WEB_SEARCH_PROVIDER to your chosen search vendor.",
        "Set OCF_WEB_SEARCH_API_KEY if your provider needs a key.",
        "See examples/provider_adapters/web_search_adapter_example.py.",
    ),
    "web_fetch": (
        "Use this for fetching and extracting pages from URLs.",
        "Set OCF_WEB_FETCH_PROVIDER to your chosen fetch/extraction adapter.",
        "Some adapters may not require an API key.",
        "See examples/provider_adapters/web_fetch_adapter_example.py.",
    ),
}


@dataclass(frozen=True)
class ProviderGuideReport:
    provider: str
    lines: Sequence[str] = field(default_factory=tuple)
    errors: Sequence[str] = field(default_factory=tuple)

    @property
    def success(self) -> bool:
        return not self.errors

    def render_lines(self) -> Sequence[str]:
        rendered = ["provider_guide: {0}".format(self.provider)]
        rendered.extend(self.lines)
        if self.errors:
            rendered.append("errors:")
            rendered.extend("- {0}".format(error) for error in self.errors)
        return rendered


def build_provider_guide(provider_name: str = "all") -> ProviderGuideReport:
    registry = ProviderRegistry.build_default()
    statuses = {status.provider: status for status in registry.list_providers()}
    capabilities_by_provider = {}
    for capability in registry.list_capabilities():
        capabilities_by_provider.setdefault(capability.provider, []).append(capability)

    requested = provider_name.strip().lower() if provider_name else "all"
    if requested == "all":
        providers = sorted(statuses)
    elif requested in statuses:
        providers = [requested]
    else:
        return ProviderGuideReport(
            provider=requested,
            errors=("unknown provider `{0}`. Known providers: {1}".format(requested, ", ".join(sorted(statuses))),),
        )

    lines = []
    for provider in providers:
        status = statuses[provider]
        lines.append("")
        lines.append("{0}".format(status.render_line()))
        setup_notes = PROVIDER_SETUP_NOTES.get(provider, ())
        if setup_notes:
            lines.append("setup:")
            lines.extend("- {0}".format(note) for note in setup_notes)
        capabilities = capabilities_by_provider.get(provider, [])
        if capabilities:
            lines.append("capabilities:")
            lines.extend("- {0}: {1}".format(cap.name, cap.description) for cap in capabilities)
        if status.missing_env_vars:
            lines.append("missing_env_vars:")
            lines.extend("- {0}".format(env_var) for env_var in status.missing_env_vars)
    lines.append("")
    lines.append("docs: docs/PROVIDER_SETUP.md and docs/PROVIDER_ADAPTERS.md")
    return ProviderGuideReport(provider=requested, lines=tuple(lines))

