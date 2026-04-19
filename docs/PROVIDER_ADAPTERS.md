# Provider Adapter Examples

Providers let workers call external systems through stable framework capabilities.

The framework ships provider families for:

- YouTube
- transcripts
- web search
- web fetch

The key design rule is simple: workers ask for capabilities; provider adapters handle vendor-specific auth, request formats, retries, and response normalization.

## Adapter Contract

A provider adapter should:

- expose capability names already known to the framework
- return `ProviderCallResult`
- never leak API keys into output payloads or evidence files
- normalize vendor responses into stable dictionaries
- preserve source URLs when available
- return structured errors instead of raising for normal provider failures

## Existing Capability Names

- `youtube.search_videos`
- `youtube.get_video`
- `youtube.get_videos`
- `youtube.get_channel`
- `youtube.get_channel_uploads`
- `youtube.get_comments`
- `transcript.get_video_transcript`
- `web_search.search`
- `web_fetch.fetch_url`
- `web_fetch.fetch_urls`

## Example Files

See:

- `examples/provider_adapters/web_search_adapter_example.py`
- `examples/provider_adapters/transcript_adapter_example.py`
- `examples/provider_adapters/web_fetch_adapter_example.py`

These are intentionally not wired into the default registry. They show the shape a customizer can adapt for their chosen vendor.

For setup guidance from the CLI:

```bash
ocf provider-guide youtube
ocf doctor --providers
```

## Evidence

Every successful or failed provider call should become an evidence record.

Evidence records help future workers:

- reuse prior research
- avoid re-fetching the same context
- audit why an idea, package, or recommendation was generated

## Security

Do not write secrets to:

- markdown content items
- run logs
- eval logs
- evidence records
- memory entries

Use environment variables for keys and keep `.env` ignored.
