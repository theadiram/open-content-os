"""Example web-fetch provider adapter."""

from datetime import datetime, timezone

from content_agent_framework.providers import ProviderCallResult
from content_agent_framework.providers.web_fetch import WebFetchProviderClient


class ExampleWebFetchProviderClient(WebFetchProviderClient):
    """Example shape for page fetch and extraction."""

    def call(self, capability_name, payload):
        capability = self.require_capability(capability_name)
        availability = self.capability_availability(capability_name)
        fetched_at = datetime.now(timezone.utc).isoformat()
        if not availability.configured:
            return ProviderCallResult(
                ok=False,
                provider=self.definition.name,
                capability=capability.name,
                input_payload=dict(payload),
                fetched_at=fetched_at,
                error_code="missing_config",
                error_message="Set the required web fetch environment variables.",
            )

        urls = []
        if capability.name == "web_fetch.fetch_urls":
            urls = [str(url) for url in payload.get("urls", [])]
        else:
            urls = [str(payload.get("url", ""))]

        # Replace this block with HTTP fetch plus readability/extraction.
        pages = [
            {
                "url": url,
                "title": "Example fetched page",
                "text": "Replace this with extracted page text.",
            }
            for url in urls
            if url
        ]

        return ProviderCallResult(
            ok=True,
            provider=self.definition.name,
            capability=capability.name,
            input_payload=dict(payload),
            output_payload={"pages": pages},
            source_urls=[page["url"] for page in pages],
            fetched_at=fetched_at,
        )

