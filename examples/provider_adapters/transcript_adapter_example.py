"""Example transcript provider adapter."""

from datetime import datetime, timezone

from content_agent_framework.providers import ProviderCallResult
from content_agent_framework.providers.transcript import TranscriptProviderClient


class ExampleTranscriptProviderClient(TranscriptProviderClient):
    """Example shape for transcript retrieval."""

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
                error_message="Set the required transcript environment variables.",
            )

        video_id = str(payload.get("video_id") or payload.get("url") or "").strip()

        # Replace this block with your vendor request.
        transcript_segments = [
            {
                "start_seconds": 0,
                "end_seconds": 10,
                "text": "Replace this with transcript text from your provider.",
            }
        ]

        return ProviderCallResult(
            ok=True,
            provider=self.definition.name,
            capability=capability.name,
            input_payload={"video_id": video_id},
            output_payload={
                "video_id": video_id,
                "language": "en",
                "segments": transcript_segments,
                "plain_text": " ".join(segment["text"] for segment in transcript_segments),
            },
            source_urls=[str(payload.get("url"))] if payload.get("url") else [],
            fetched_at=fetched_at,
        )

