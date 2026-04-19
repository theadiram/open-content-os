# Changelog

All notable changes to Open Content Framework will be documented here.

The project is currently in public alpha.

## 0.1.0 - Public Alpha

### Added

- Local-first markdown content item model.
- Generic long-form workflow.
- Creator profiles, workflow packs, skill packs, and eval packs.
- Stage planning and execution runtime.
- Generic baseline workers for ideation, validation, packaging, draft direction, and final production.
- Human review actions for approve, revise, reject, skip, and complete human stage.
- Lock enforcement for protected sections.
- Queue runner for batch processing content items.
- Rule-based eval runtime.
- Memory runtime with candidates, promotion, rejection, and worker guidance.
- Provider and evidence infrastructure.
- YouTube Data API v3 adapter shape.
- `ocf.toml` project config.
- `ocf` CLI entry point.
- `doctor`, `init`, `new-item`, and `status` commands.
- Custom worker module loading through `ocf.toml`.
- Public-alpha docs, templates, and example creator pack.
- Pack import/export commands.
- Demo runner command.
- Detailed status/dashboard command.
- Provider guide command.
- Sample run docs and custom worker tutorial.

### Known Alpha Limits

- Transcript, web search, and web fetch providers are stub-first.
- Custom worker plugin API is intentionally small.
- No dashboard or Notion sync yet.
- No true parallel multi-agent runtime yet.
- Generic workers are useful baselines, not a replacement for creator taste.
