"""Provider client definitions for the tool/provider layer."""

from .base import (
    BaseProviderClient,
    CapabilityAvailability,
    CapabilityDefinition,
    ProviderCallResult,
    ProviderDefinition,
    ProviderStatus,
)
from .transcript import TranscriptProviderClient, TRANSCRIPT_PROVIDER_DEFINITION
from .web_fetch import WebFetchProviderClient, WEB_FETCH_PROVIDER_DEFINITION
from .web_search import WebSearchProviderClient, WEB_SEARCH_PROVIDER_DEFINITION
from .youtube import YouTubeProviderClient, YOUTUBE_PROVIDER_DEFINITION

__all__ = [
    "BaseProviderClient",
    "CapabilityAvailability",
    "CapabilityDefinition",
    "ProviderCallResult",
    "ProviderDefinition",
    "ProviderStatus",
    "TranscriptProviderClient",
    "TRANSCRIPT_PROVIDER_DEFINITION",
    "WebFetchProviderClient",
    "WEB_FETCH_PROVIDER_DEFINITION",
    "WebSearchProviderClient",
    "WEB_SEARCH_PROVIDER_DEFINITION",
    "YouTubeProviderClient",
    "YOUTUBE_PROVIDER_DEFINITION",
]
