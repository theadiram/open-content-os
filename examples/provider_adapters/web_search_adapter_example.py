"""Example web-search provider adapter.

This file is intentionally not wired into the default registry.
Copy the pattern into your own provider module when integrating a vendor.
"""

from datetime import datetime, timezone

from content_agent_framework.providers import ProviderCallResult
from content_agent_framework.providers.web_search import WebSearchProviderClient


class ExampleWebSearchProviderClient(WebSearchProviderClient):
    """Example shape for a real web-search adapter."""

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
                error_message="Set the required web search environment variables.",
            )

        query = str(payload.get("query", "")).strip()
        limit = int(payload.get("limit", 5))

        # Replace this block with your vendor request.
        normalized_results = [
            {
                "title": "Example result",
                "url": "https://example.com",
                "snippet": "Replace this with a real search result.",
                "rank": 1,
            }
        ][:limit]

        return ProviderCallResult(
            ok=True,
            provider=self.definition.name,
            capability=capability.name,
            input_payload={"query": query, "limit": limit},
            output_payload={"results": normalized_results},
            source_urls=[result["url"] for result in normalized_results],
            fetched_at=fetched_at,
        )

