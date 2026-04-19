"""Stub web-search provider definition.

Users customizing the framework should wire their preferred search provider via
the env vars below and replace the stub implementation later.
"""

from .base import BaseProviderClient, CapabilityDefinition, ProviderDefinition


WEB_SEARCH_PROVIDER_DEFINITION = ProviderDefinition(
    name="web_search",
    description="General web search for non-YouTube research context.",
    required_env_vars=("OCF_WEB_SEARCH_PROVIDER", "OCF_WEB_SEARCH_API_KEY"),
    capabilities={
        "web_search.search": CapabilityDefinition(
            name="web_search.search",
            provider="web_search",
            description="Search the web for supporting context outside YouTube.",
        ),
    },
)


class WebSearchProviderClient(BaseProviderClient):
    """Stub client for general web-search adapters."""

    def __init__(self, env=None) -> None:
        super().__init__(definition=WEB_SEARCH_PROVIDER_DEFINITION, env=env)
