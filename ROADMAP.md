# Roadmap

Open Content Framework is currently a strong public-alpha foundation.

The goal is not to pretend it is finished. The goal is to make the alpha valuable, inspectable, and easy to customize.

## Ready For Public Alpha

- Local-first markdown content items
- MIT license
- `ocf` CLI entry point
- `ocf.toml` project config
- `doctor`, `init`, `new-item`, and `status` commands
- Generic long-form workflow
- Creator profiles
- Skill packs
- Eval packs
- Stage planning
- Stage execution
- Generic baseline workers
- Human review controls
- Lock enforcement
- Queue runner
- Eval runtime
- Memory runtime
- Provider and evidence infrastructure
- YouTube Data API v3 adapter shape
- Unit test coverage for core runtime behavior
- `AGENTS.md` for coding-agent setup
- GitHub Actions test workflow
- Issue templates and pull request template
- Public-alpha changelog and release checklist
- Complete `real_problem_solver` example creator pack
- Provider adapter examples
- Pack import/export commands
- Demo runner command
- Detailed status/dashboard command
- Provider guide command
- Sample run and custom worker tutorial docs

## Highest-Leverage Next Work

1. Provider adapter completion for transcripts, web search, and web fetch.
2. Better example packs for different content types.
3. A richer local dashboard or TUI for reviews, queue runs, and memory.
4. Stronger eval authoring examples.
5. Release automation.
6. More integration tests that run full workflows end to end.

## Later

- True parallel multi-agent execution
- Model-backed evaluator agents
- Notion or CMS sync
- YouTube Analytics provider for owned channels
- Dashboard analytics
- Versioned workflow migrations
- Remote/shared team mode

## Release Gates Before A Serious Public Launch

- Confirm license choice before first major release.
- Add package publishing instructions.
- Add more complete customization walkthroughs.
- Add a clean example repository or sample creator pack.
- Remove any project-specific private assumptions.
- Confirm generated runtime folders are ignored.
- Run the full test suite from a clean clone.
