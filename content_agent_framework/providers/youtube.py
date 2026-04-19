"""YouTube provider adapter scaffolding.

This module ships a real adapter shape for YouTube Data API v3, but does not
ship any API keys. A framework customizer can set:

- `OCF_YOUTUBE_PROVIDER=youtube_data_api_v3`
- `OCF_YOUTUBE_API_KEY=<their-key>`

and the adapter will be ready to make live requests. The framework still treats
this as infrastructure: users may replace or extend this adapter with their own
provider strategy later.
"""

from __future__ import annotations

import json
from typing import Mapping, Optional, Sequence
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import urlopen

from .base import BaseProviderClient, CapabilityDefinition, ProviderCallResult, ProviderDefinition


YOUTUBE_DATA_API_V3 = "youtube_data_api_v3"
SUPPORTED_YOUTUBE_PROVIDERS = {
    YOUTUBE_DATA_API_V3,
    "youtube_data_api",
    "youtube_v3",
}


YOUTUBE_PROVIDER_DEFINITION = ProviderDefinition(
    name="youtube",
    description="YouTube discovery, video metadata, channel metadata, and comments.",
    required_env_vars=("OCF_YOUTUBE_PROVIDER", "OCF_YOUTUBE_API_KEY"),
    optional_env_vars=("OCF_YOUTUBE_API_BASE_URL", "OCF_YOUTUBE_TIMEOUT_SECONDS"),
    capabilities={
        "youtube.search_videos": CapabilityDefinition(
            name="youtube.search_videos",
            provider="youtube",
            description="Search YouTube videos for research and outlier discovery.",
        ),
        "youtube.get_video": CapabilityDefinition(
            name="youtube.get_video",
            provider="youtube",
            description="Fetch normalized metadata for one YouTube video.",
        ),
        "youtube.get_videos": CapabilityDefinition(
            name="youtube.get_videos",
            provider="youtube",
            description="Fetch normalized metadata for many YouTube videos.",
        ),
        "youtube.get_channel": CapabilityDefinition(
            name="youtube.get_channel",
            provider="youtube",
            description="Fetch normalized metadata for one YouTube channel.",
        ),
        "youtube.get_channel_uploads": CapabilityDefinition(
            name="youtube.get_channel_uploads",
            provider="youtube",
            description="Fetch recent uploads from a YouTube channel.",
        ),
        "youtube.get_comments": CapabilityDefinition(
            name="youtube.get_comments",
            provider="youtube",
            description="Fetch top or recent comments for one YouTube video.",
        ),
    },
)


class YouTubeProviderClient(BaseProviderClient):
    """Provider client with a YouTube Data API v3 implementation path."""

    def __init__(self, env=None) -> None:
        super().__init__(definition=YOUTUBE_PROVIDER_DEFINITION, env=env)

    def call(self, capability_name: str, payload: Mapping[str, object]) -> ProviderCallResult:
        availability = self.capability_availability(capability_name)
        if not availability.configured:
            return super().call(capability_name, payload)

        provider_name = str(self.env.get("OCF_YOUTUBE_PROVIDER", "")).strip().lower()
        if provider_name not in SUPPORTED_YOUTUBE_PROVIDERS:
            return ProviderCallResult(
                ok=False,
                provider=self.definition.name,
                capability=capability_name,
                input_payload=dict(payload),
                fetched_at=self._now(),
                error_code="unsupported_provider",
                error_message=(
                    "Unsupported YouTube provider '{0}'. Set OCF_YOUTUBE_PROVIDER to "
                    "`youtube_data_api_v3` or replace this adapter.".format(provider_name or "<empty>")
                ),
            )

        try:
            if capability_name == "youtube.search_videos":
                return self._search_videos(payload)
            if capability_name == "youtube.get_video":
                return self._get_video(payload)
            if capability_name == "youtube.get_videos":
                return self._get_videos(payload)
            if capability_name == "youtube.get_channel":
                return self._get_channel(payload)
            if capability_name == "youtube.get_channel_uploads":
                return self._get_channel_uploads(payload)
            if capability_name == "youtube.get_comments":
                return self._get_comments(payload)
        except Exception as error:  # pragma: no cover - defensive provider surface
            return ProviderCallResult(
                ok=False,
                provider=self.definition.name,
                capability=capability_name,
                input_payload=dict(payload),
                fetched_at=self._now(),
                error_code="provider_runtime_error",
                error_message=str(error),
            )

        return super().call(capability_name, payload)

    def _search_videos(self, payload: Mapping[str, object]) -> ProviderCallResult:
        query = str(payload.get("query", "")).strip()
        if not query:
            return self._bad_request("youtube.search_videos", payload, "Missing required `query`.")

        max_results = int(payload.get("max_results", 10))
        search_data = self._request_json(
            "search",
            {
                "part": "snippet",
                "q": query,
                "type": "video",
                "maxResults": str(max_results),
                "order": str(payload.get("order", "relevance")),
            },
        )
        search_items = search_data.get("items", [])
        video_ids = [
            item.get("id", {}).get("videoId")
            for item in search_items
            if isinstance(item.get("id", {}), dict) and item.get("id", {}).get("videoId")
        ]
        details_map = {}
        if video_ids:
            details = self._request_json(
                "videos",
                {
                    "part": "snippet,statistics,contentDetails",
                    "id": ",".join(video_ids),
                    "maxResults": str(len(video_ids)),
                },
            )
            details_map = {
                item.get("id"): item
                for item in details.get("items", [])
                if item.get("id")
            }

        normalized_items = []
        for search_item in search_items:
            video_id = search_item.get("id", {}).get("videoId")
            details_item = details_map.get(video_id)
            normalized_items.append(self._normalize_video(details_item or search_item, search_snippet=search_item.get("snippet")))

        return ProviderCallResult(
            ok=True,
            provider=self.definition.name,
            capability="youtube.search_videos",
            input_payload=dict(payload),
            output_payload={
                "query": query,
                "total_results": search_data.get("pageInfo", {}).get("totalResults"),
                "items": normalized_items,
            },
            source_urls=tuple(item["url"] for item in normalized_items if item.get("url")),
            fetched_at=self._now(),
        )

    def _get_video(self, payload: Mapping[str, object]) -> ProviderCallResult:
        video_id = self._resolve_video_id(payload)
        if not video_id:
            return self._bad_request(
                "youtube.get_video",
                payload,
                "Provide `video_id`, `id`, or a YouTube `url`.",
            )

        data = self._request_json(
            "videos",
            {
                "part": "snippet,statistics,contentDetails",
                "id": video_id,
                "maxResults": "1",
            },
        )
        items = data.get("items", [])
        if not items:
            return self._not_found("youtube.get_video", payload, "No video found for '{0}'.".format(video_id))
        video = self._normalize_video(items[0])
        return ProviderCallResult(
            ok=True,
            provider=self.definition.name,
            capability="youtube.get_video",
            input_payload=dict(payload),
            output_payload={"video": video},
            source_urls=(video["url"],) if video.get("url") else tuple(),
            fetched_at=self._now(),
        )

    def _get_videos(self, payload: Mapping[str, object]) -> ProviderCallResult:
        raw_ids = payload.get("video_ids", payload.get("ids", []))
        if isinstance(raw_ids, str):
            raw_ids = [value.strip() for value in raw_ids.split(",") if value.strip()]
        video_ids = [str(value).strip() for value in raw_ids or [] if str(value).strip()]
        if not video_ids:
            return self._bad_request("youtube.get_videos", payload, "Provide `video_ids` or `ids`.")

        data = self._request_json(
            "videos",
            {
                "part": "snippet,statistics,contentDetails",
                "id": ",".join(video_ids),
                "maxResults": str(len(video_ids)),
            },
        )
        videos = [self._normalize_video(item) for item in data.get("items", [])]
        return ProviderCallResult(
            ok=True,
            provider=self.definition.name,
            capability="youtube.get_videos",
            input_payload=dict(payload),
            output_payload={"videos": videos},
            source_urls=tuple(video["url"] for video in videos if video.get("url")),
            fetched_at=self._now(),
        )

    def _get_channel(self, payload: Mapping[str, object]) -> ProviderCallResult:
        channel_id = self._resolve_channel_id(payload)
        if not channel_id:
            return self._bad_request(
                "youtube.get_channel",
                payload,
                "Provide `channel_id`, `id`, or a YouTube channel `url`.",
            )

        data = self._request_json(
            "channels",
            {
                "part": "snippet,statistics",
                "id": channel_id,
                "maxResults": "1",
            },
        )
        items = data.get("items", [])
        if not items:
            return self._not_found("youtube.get_channel", payload, "No channel found for '{0}'.".format(channel_id))
        channel = self._normalize_channel(items[0])
        return ProviderCallResult(
            ok=True,
            provider=self.definition.name,
            capability="youtube.get_channel",
            input_payload=dict(payload),
            output_payload={"channel": channel},
            source_urls=(channel["url"],) if channel.get("url") else tuple(),
            fetched_at=self._now(),
        )

    def _get_channel_uploads(self, payload: Mapping[str, object]) -> ProviderCallResult:
        channel_id = self._resolve_channel_id(payload)
        if not channel_id:
            return self._bad_request(
                "youtube.get_channel_uploads",
                payload,
                "Provide `channel_id`, `id`, or a YouTube channel `url`.",
            )

        max_results = int(payload.get("max_results", 10))
        search_data = self._request_json(
            "search",
            {
                "part": "snippet",
                "channelId": channel_id,
                "type": "video",
                "order": str(payload.get("order", "date")),
                "maxResults": str(max_results),
            },
        )
        video_ids = [
            item.get("id", {}).get("videoId")
            for item in search_data.get("items", [])
            if isinstance(item.get("id", {}), dict) and item.get("id", {}).get("videoId")
        ]
        details = {"items": []}
        if video_ids:
            details = self._request_json(
                "videos",
                {
                    "part": "snippet,statistics,contentDetails",
                    "id": ",".join(video_ids),
                    "maxResults": str(len(video_ids)),
                },
            )
        videos = [self._normalize_video(item) for item in details.get("items", [])]
        return ProviderCallResult(
            ok=True,
            provider=self.definition.name,
            capability="youtube.get_channel_uploads",
            input_payload=dict(payload),
            output_payload={"channel_id": channel_id, "videos": videos},
            source_urls=tuple(video["url"] for video in videos if video.get("url")),
            fetched_at=self._now(),
        )

    def _get_comments(self, payload: Mapping[str, object]) -> ProviderCallResult:
        video_id = self._resolve_video_id(payload)
        if not video_id:
            return self._bad_request(
                "youtube.get_comments",
                payload,
                "Provide `video_id`, `id`, or a YouTube `url`.",
            )

        max_results = int(payload.get("max_results", 20))
        data = self._request_json(
            "commentThreads",
            {
                "part": "snippet",
                "videoId": video_id,
                "maxResults": str(max_results),
                "order": str(payload.get("order", "relevance")),
                "textFormat": "plainText",
            },
        )
        comments = [self._normalize_comment(item) for item in data.get("items", [])]
        return ProviderCallResult(
            ok=True,
            provider=self.definition.name,
            capability="youtube.get_comments",
            input_payload=dict(payload),
            output_payload={"video_id": video_id, "comments": comments},
            source_urls=("https://www.youtube.com/watch?v={0}".format(video_id),),
            fetched_at=self._now(),
        )

    def _request_json(self, endpoint: str, params: Mapping[str, object]) -> Mapping[str, object]:
        query = dict(params)
        query["key"] = str(self.env.get("OCF_YOUTUBE_API_KEY", "")).strip()
        base_url = str(
            self.env.get("OCF_YOUTUBE_API_BASE_URL", "https://www.googleapis.com/youtube/v3")
        ).rstrip("/")
        timeout_seconds = float(self.env.get("OCF_YOUTUBE_TIMEOUT_SECONDS", "20"))
        url = "{0}/{1}?{2}".format(base_url, endpoint, urlencode(query, doseq=True))
        with urlopen(url, timeout=timeout_seconds) as response:  # pragma: no cover - exercised via real config
            return json.loads(response.read().decode("utf-8"))

    def _resolve_video_id(self, payload: Mapping[str, object]) -> str:
        for key in ("video_id", "id"):
            value = str(payload.get(key, "")).strip()
            if value:
                return value
        url = str(payload.get("url", "")).strip()
        if not url:
            return ""
        parsed = urlparse(url)
        if parsed.hostname in {"youtu.be", "www.youtu.be"}:
            return parsed.path.strip("/")
        query = parse_qs(parsed.query)
        return str(query.get("v", [""])[0]).strip()

    def _resolve_channel_id(self, payload: Mapping[str, object]) -> str:
        for key in ("channel_id", "id"):
            value = str(payload.get(key, "")).strip()
            if value:
                return value
        url = str(payload.get("url", "")).strip()
        if not url:
            return ""
        path_parts = [part for part in urlparse(url).path.split("/") if part]
        if len(path_parts) >= 2 and path_parts[0] == "channel":
            return path_parts[1]
        return ""

    def _normalize_video(
        self,
        item: Mapping[str, object],
        search_snippet: Optional[Mapping[str, object]] = None,
    ) -> Mapping[str, object]:
        snippet = self._as_mapping(item.get("snippet")) or self._as_mapping(search_snippet)
        statistics = self._as_mapping(item.get("statistics"))
        content_details = self._as_mapping(item.get("contentDetails"))
        video_id = str(item.get("id", "")).strip()
        if isinstance(item.get("id"), Mapping):
            video_id = str(self._as_mapping(item.get("id")).get("videoId", "")).strip()
        channel_id = str(snippet.get("channelId", "")).strip()
        return {
            "video_id": video_id,
            "title": str(snippet.get("title", "")).strip(),
            "url": "https://www.youtube.com/watch?v={0}".format(video_id) if video_id else "",
            "channel_id": channel_id,
            "channel_name": str(snippet.get("channelTitle", "")).strip(),
            "channel_url": "https://www.youtube.com/channel/{0}".format(channel_id) if channel_id else "",
            "published_at": str(snippet.get("publishedAt", "")).strip(),
            "duration": str(content_details.get("duration", "")).strip(),
            "view_count": self._to_int(statistics.get("viewCount")),
            "like_count": self._to_int(statistics.get("likeCount")),
            "comment_count": self._to_int(statistics.get("commentCount")),
            "description": str(snippet.get("description", "")).strip(),
            "thumbnail_url": self._best_thumbnail_url(snippet.get("thumbnails")),
        }

    def _normalize_channel(self, item: Mapping[str, object]) -> Mapping[str, object]:
        snippet = self._as_mapping(item.get("snippet"))
        statistics = self._as_mapping(item.get("statistics"))
        channel_id = str(item.get("id", "")).strip()
        return {
            "channel_id": channel_id,
            "channel_name": str(snippet.get("title", "")).strip(),
            "url": "https://www.youtube.com/channel/{0}".format(channel_id) if channel_id else "",
            "subscriber_count": self._to_int(statistics.get("subscriberCount")),
            "video_count": self._to_int(statistics.get("videoCount")),
            "view_count": self._to_int(statistics.get("viewCount")),
            "description": str(snippet.get("description", "")).strip(),
            "thumbnail_url": self._best_thumbnail_url(snippet.get("thumbnails")),
        }

    def _normalize_comment(self, item: Mapping[str, object]) -> Mapping[str, object]:
        snippet = (
            self._as_mapping(item.get("snippet"))
            .get("topLevelComment", {})
            .get("snippet", {})
        )
        snippet = self._as_mapping(snippet)
        comment_id = str(
            self._as_mapping(item.get("snippet")).get("topLevelComment", {})
            .get("id", "")
        ).strip()
        return {
            "comment_id": comment_id,
            "author": str(snippet.get("authorDisplayName", "")).strip(),
            "text": str(snippet.get("textDisplay", "")).strip(),
            "like_count": self._to_int(snippet.get("likeCount")) or 0,
            "published_at": str(snippet.get("publishedAt", "")).strip(),
            "updated_at": str(snippet.get("updatedAt", "")).strip(),
        }

    def _best_thumbnail_url(self, thumbnails) -> str:
        mapping = self._as_mapping(thumbnails)
        for key in ("maxres", "standard", "high", "medium", "default"):
            value = self._as_mapping(mapping.get(key))
            url = str(value.get("url", "")).strip()
            if url:
                return url
        return ""

    def _as_mapping(self, value) -> Mapping[str, object]:
        return value if isinstance(value, Mapping) else {}

    def _to_int(self, value) -> Optional[int]:
        if value in (None, ""):
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    def _bad_request(self, capability: str, payload: Mapping[str, object], message: str) -> ProviderCallResult:
        return ProviderCallResult(
            ok=False,
            provider=self.definition.name,
            capability=capability,
            input_payload=dict(payload),
            fetched_at=self._now(),
            error_code="bad_request",
            error_message=message,
        )

    def _not_found(self, capability: str, payload: Mapping[str, object], message: str) -> ProviderCallResult:
        return ProviderCallResult(
            ok=False,
            provider=self.definition.name,
            capability=capability,
            input_payload=dict(payload),
            fetched_at=self._now(),
            error_code="not_found",
            error_message=message,
        )

    def _now(self) -> str:
        from datetime import datetime, timezone

        return datetime.now(timezone.utc).isoformat()
