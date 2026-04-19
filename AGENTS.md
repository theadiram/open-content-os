# AGENTS.md

This file is for Codex, Claude Code, and other coding agents working inside this repository.

## What This Project Is

Open Content Framework is a local-first, markdown-first framework for building customizable content-agent systems.

The framework should stay generic. Creator-specific behavior belongs in creator profiles, workflows, skills, evals, providers, and custom workers.

## Fast Start

Run:

```bash
python3 -m unittest discover -s tests -q
python3 -m content_agent_framework doctor
python3 -m content_agent_framework status
python3 -m content_agent_framework status --details
python3 -m content_agent_framework run-demo
python3 -m content_agent_framework plan content/demo_longform_item.md
```

If installed locally:

```bash
ocf doctor
ocf status
ocf plan content/demo_longform_item.md
```

## Safe Customization Order

When a user asks you to customize this framework for them, prefer this order:

1. Create or edit `ocf.toml`.
2. Create or edit a creator profile in `creator_profiles/`.
3. Create or edit content items in `content/`.
4. Create or edit workflow packs in `workflows/`.
5. Create or edit skill packs in `skill/`.
6. Create or edit eval packs in `evals/`.
7. Configure providers through env vars and provider adapters.
8. Add custom workers through `ocf.toml`.
9. Edit framework core only when improving generic engine behavior.

Do not start by editing the engine unless the task clearly requires engine behavior changes.

## Important Commands

```bash
python3 -m content_agent_framework doctor
python3 -m content_agent_framework init ../my_content_system
python3 -m content_agent_framework --project-root ../my_content_system new-item "Video Title" --raw-idea "Raw idea"
python3 -m content_agent_framework --project-root ../my_content_system run-stage content/video_title.md
python3 -m content_agent_framework --project-root ../my_content_system run-queue
python3 -m content_agent_framework --project-root ../my_content_system status
python3 -m content_agent_framework import-pack examples/creator_packs/real_problem_solver ../my_problem_solver_system
python3 -m content_agent_framework export-pack ../my_exported_pack --include-content
python3 -m content_agent_framework provider-guide all
```

## No-API Mode

The framework can run without external LLM APIs.

In no-API mode:

- in-process Python workers execute stages
- outputs are generic baseline artifacts
- provider calls degrade safely with warnings
- the coding agent can still customize files and run the workflow

No-API mode is useful for setup, local testing, workflow design, skill design, eval design, and basic content-system iteration.

## Provider/API Mode

For live research, users may configure provider env vars:

- `OCF_YOUTUBE_PROVIDER`
- `OCF_YOUTUBE_API_KEY`
- `OCF_TRANSCRIPT_PROVIDER`
- `OCF_TRANSCRIPT_API_KEY`
- `OCF_WEB_SEARCH_PROVIDER`
- `OCF_WEB_SEARCH_API_KEY`
- `OCF_WEB_FETCH_PROVIDER`

Do not invent or include API keys. Leave placeholders and tell the user where to put their own keys.

## Custom Workers

Custom workers are loaded through `ocf.toml`:

```toml
[workers]
modules = ["my_workers.py"]
```

The module should expose either:

```python
def register_workers():
    return {"my_agent": MyWorker()}
```

or:

```python
WORKER_REGISTRY = {"my_agent": MyWorker()}
```

Workers must expose `run(packet)` and return `WorkerResult` or a compatible dict.

## What Not To Commit

Runtime artifacts should usually stay local:

- `runs/`
- `reviews/`
- `locks/`
- `queue_runs/`
- `eval_runs/`
- `memory/`
- `evidence/`
- `.env`

## Verification

Before finishing any code change, run:

```bash
python3 -m unittest discover -s tests -q
python3 -m content_agent_framework doctor
```

If you changed docs only, tests are still preferred because docs often reference real commands.

## Design Rule

Keep the boundary clear:

- Core engine: loading, planning, execution, state, locks, eval runtime, memory runtime, providers, queue.
- Custom system: creator profile, workflow, skills, evals, provider choices, custom workers, content items.

When in doubt, make the generic engine smaller and the customization layer more explicit.
