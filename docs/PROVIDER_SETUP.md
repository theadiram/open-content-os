# Provider Setup

Providers let workers access external information while keeping calls permissioned and inspectable.

The framework currently defines provider families for:

- YouTube
- transcripts
- web search
- web fetch

Only the YouTube Data API v3 path has a concrete adapter shape in the core. The other families are ready for custom adapters.

For adapter implementation examples, read `docs/PROVIDER_ADAPTERS.md` and inspect `examples/provider_adapters/`.

## Environment Variables

Copy the example file if you want local env configuration:

```bash
cp .env.example .env
```

The framework reads environment variables from the shell. It does not automatically load `.env` yet.

You can export values manually, or load them in your shell before running commands:

```bash
set -a
source .env
set +a
```

Then check provider status:

```bash
ocf list-providers
ocf list-capabilities
ocf provider-guide all
```

## YouTube Data API v3

Set:

```bash
OCF_YOUTUBE_PROVIDER=youtube_data_api_v3
OCF_YOUTUBE_API_KEY=<your-api-key>
```

Optional:

```bash
OCF_YOUTUBE_API_BASE_URL=https://www.googleapis.com/youtube/v3
OCF_YOUTUBE_TIMEOUT_SECONDS=20
```

Supported capability shapes:

- `youtube.search_videos`
- `youtube.get_video`
- `youtube.get_videos`
- `youtube.get_channel`
- `youtube.get_channel_uploads`
- `youtube.get_comments`

The adapter normalizes API responses before workers see them.

## Transcript Provider

Set:

```bash
OCF_TRANSCRIPT_PROVIDER=<your-provider>
OCF_TRANSCRIPT_API_KEY=<your-key-if-needed>
```

Suggested adapter options:

- local transcript library
- paid transcript API
- scraper service
- custom internal transcript store

Expected capability:

- `transcript.get_video_transcript`

## Web Search Provider

Set:

```bash
OCF_WEB_SEARCH_PROVIDER=<your-provider>
OCF_WEB_SEARCH_API_KEY=<your-key-if-needed>
```

Suggested adapter options:

- Brave Search
- Tavily
- Serper
- Exa
- custom search backend

Expected capability:

- `web_search.search`

## Web Fetch Provider

Set:

```bash
OCF_WEB_FETCH_PROVIDER=<your-provider>
```

Suggested adapter options:

- plain HTTP fetch
- readability extractor
- browser automation reader
- internal document store

Expected capabilities:

- `web_fetch.fetch_url`
- `web_fetch.fetch_urls`

## Evidence Storage

Every provider call should become an evidence record in:

```text
evidence/
```

Evidence records should preserve:

- provider name
- capability
- input payload
- normalized output payload
- source URLs
- fetch time
- error details, if any

This lets future workers reuse evidence without re-fetching, and lets humans audit why a recommendation was made.

## Provider Design Rule

Keep provider logic boring and isolated.

Workers should ask for capabilities. Providers should handle vendor-specific auth, request shape, response normalization, and error messages.

That separation makes it possible for one creator to use YouTube Data API directly while another creator uses a scraping vendor or an internal dataset.
