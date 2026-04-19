"""Stub web-fetch provider definition.

Users customizing the framework can choose whether this is a plain HTTP fetcher,
reader service, or another extraction layer. No API key is required by default,
but the provider name should still be supplied so the framework knows which
adapter to use later.
"""

from .base import BaseProviderClient, CapabilityDefinition, ProviderDefinition


WEB_FETCH_PROVIDER_DEFINITION = ProviderDefinition(
    name="web_fetch",
    description="Page fetch and extraction for evidence gathering.",
    required_env_vars=("OCF_WEB_FETCH_PROVIDER",),
    capabilities={
        "web_fetch.fetch_url": CapabilityDefinition(
            name="web_fetch.fetch_url",
            provider="web_fetch",
            description="Fetch and normalize one URL for research evidence.",
        ),
        "web_fetch.fetch_urls": CapabilityDefinition(
            name="web_fetch.fetch_urls",
            provider="web_fetch",
            description="Fetch and normalize multiple URLs for research evidence.",
        ),
    },
)


class WebFetchProviderClient(BaseProviderClient):
    """Stub client for page-fetch adapters."""

    def __init__(self, env=None) -> None:
        super().__init__(definition=WEB_FETCH_PROVIDER_DEFINITION, env=env)
