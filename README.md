# Open Content Framework

Open Content Framework is a local-first, markdown-first engine for building customizable content-agent systems.

It is for creators, builders, educators, researchers, and teams who want a repeatable content workflow without hiding their thinking inside a closed app or one giant prompt.

The framework gives you:

- markdown content items as the source of truth
- creator profiles for brand, taste, audience, and voice
- workflow packs for stage-by-stage content operations
- skill packs for reusable instructions
- eval packs for quality checks
- memory that learns from repeated runs
- provider infrastructure for YouTube, transcripts, web search, and web fetch
- human review, revision, rejection, locks, queue runs, and run logs

This repository is a public-alpha foundation. It is useful today for advanced builders who are comfortable customizing markdown, JSON, and Python. It is not trying to be a polished SaaS app yet.

## Quick Start

From the project root:

```bash
pip install -e .
ocf doctor
ocf run-demo
ocf list-workflows
ocf list-content
ocf inspect-item content/demo_longform_item.md
ocf plan content/demo_longform_item.md
ocf run-stage content/demo_longform_item.md
```

If your Python environment blocks build isolation or cannot reach PyPI, use `pip install -e . --no-build-isolation`.

The demo item starts at `ideation`. Running a stage writes artifacts back into the markdown file and records detailed logs in ignored runtime folders such as `runs/`, `eval_runs/`, `memory/`, and `evidence/`.

## Read This Next

- [Getting started](docs/GETTING_STARTED.md): run the demo and understand the first loop.
- [Customization guide](docs/CUSTOMIZATION.md): make the framework your own without breaking the core.
- [Customization walkthrough](docs/CUSTOMIZATION_WALKTHROUGH.md): build a small creator system end to end.
- [Sample run](docs/SAMPLE_RUN.md): see what `ocf run-demo` produces.
- [Custom worker tutorial](docs/CUSTOM_WORKER_TUTORIAL.md): replace a stage worker without editing core.
- [Architecture](docs/ARCHITECTURE.md): understand how coordinator, workers, evals, memory, locks, and providers fit together.
- [Provider setup](docs/PROVIDER_SETUP.md): wire YouTube, transcript, search, and fetch providers.
- [Provider adapters](docs/PROVIDER_ADAPTERS.md): implement your own external data adapters.
- [Agent instructions](AGENTS.md): guide for Codex, Claude Code, and coding agents.
- [Roadmap](ROADMAP.md): what is ready, what is alpha, and what should come next.
- [Contributing](CONTRIBUTING.md): how to improve the framework cleanly.

## Repository Layout

```text
content_agent_framework/   Python engine
content/                   Markdown content items
creator_profiles/          Creator identity and taste profiles
workflows/                 Workflow packs
skill/                     Skill packs
evals/                     Eval packs
examples/                  Copyable starter templates
tests/                     Unit tests
docs/                      User and maintainer docs
```

## Core Idea

Most content systems become a pile of prompts.

Open Content Framework separates the system into layers:

- The engine knows how to load, plan, execute, evaluate, review, lock, queue, and remember.
- The workflow defines the stages and handoffs.
- The skills define how work should be done.
- The creator profile defines taste and identity.
- The content item stores the actual evolving artifact.

That separation is the point. The framework should be generic enough for anyone to clone, but structured enough that a serious creator can build a high-quality content operating system on top of it.

## Current Generic Workflow

The included `generic_longform` workflow moves through:

1. research and ideation
2. validation
3. title and thumbnail packaging
4. human package review
5. draft direction
6. human writing
7. final production
8. final review
9. shoot ready

Automated stages can run through the queue until they hit a human-owned checkpoint.

## What Works Today

- Workflow/profile/skill/eval/content discovery
- Markdown frontmatter and section parsing
- Stage planning and execution
- Generic baseline workers for research, validation, packaging, draft direction, and final production
- Contract, policy, and rubric eval runtime
- Human approve, revise, reject, complete, and skip actions
- Lock enforcement for protected sections
- Queue runner for multiple content items
- Memory candidates, promotion, rejection, and worker guidance injection
- Provider and evidence infrastructure
- YouTube Data API v3 adapter shape without shipping any API key

## What Is Still Alpha

- Generic workers are useful baselines, not magic taste engines.
- External providers need real API keys and, for non-YouTube providers, adapter completion.
- Custom Python worker loading exists, but the plugin API is still intentionally small.
- There is no web dashboard, Notion sync, or true parallel multi-agent runtime yet.
- There is no packaged public release workflow yet.

That is okay. The current goal is to be a clean, inspectable, valuable foundation that serious builders are not embarrassed to fork.

## Create Your Own System

Start by copying the templates in `examples/`:

- `examples/content_item_template.md`
- `examples/creator_profile_template.md`
- `examples/workflow_pack_template/workflow.json`
- `examples/skill_template/SKILL.md`
- `examples/eval_stage_template.json`
- `examples/creator_packs/real_problem_solver/`

Then read [Customization guide](docs/CUSTOMIZATION.md).

Or create a fresh starter project with:

```bash
ocf init ../my_content_system
ocf --project-root ../my_content_system doctor
ocf --project-root ../my_content_system new-item "My First Real Problem Video" --raw-idea "Can I solve one painful workflow problem with a small experiment?"
ocf import-pack examples/creator_packs/real_problem_solver ../my_problem_solver_system
```
