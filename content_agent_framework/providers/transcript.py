"""Stub transcript provider definition.

Users customizing the framework should choose and configure their own transcript
source through the env vars listed here, then replace the stub behavior with a
live adapter.
"""

from .base import BaseProviderClient, CapabilityDefinition, ProviderDefinition


TRANSCRIPT_PROVIDER_DEFINITION = ProviderDefinition(
    name="transcript",
    description="Transcript lookup and normalization for video research.",
    required_env_vars=("OCF_TRANSCRIPT_PROVIDER", "OCF_TRANSCRIPT_API_KEY"),
    capabilities={
        "transcript.get_video_transcript": CapabilityDefinition(
            name="transcript.get_video_transcript",
            provider="transcript",
            description="Fetch a normalized transcript for one video identifier or URL.",
        ),
    },
)


class TranscriptProviderClient(BaseProviderClient):
    """Stub client for transcript retrieval."""

    def __init__(self, env=None) -> None:
        super().__init__(definition=TRANSCRIPT_PROVIDER_DEFINITION, env=env)
