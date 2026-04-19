# Customization Guide

The framework is valuable because the engine is generic, but the taste layer is yours.

Do not start by rewriting the engine. Start by customizing the outer layers.

## Project Config

The central project config lives in:

```text
ocf.toml
```

Use it to define:

- default workflow
- default creator profile
- default skill pack
- default eval pack
- project paths
- runtime paths
- custom worker modules

Example custom worker registration:

```toml
[workers]
modules = ["my_workers.py"]
```

The module should expose `register_workers()` or `WORKER_REGISTRY`.

To start from an existing pack:

```bash
ocf import-pack examples/creator_packs/real_problem_solver ../my_system
```

To share your custom layer:

```bash
ocf export-pack ../my_exported_pack --include-content
```

## Recommended Customization Order

1. Creator profile
2. Content item template
3. Workflow stages
4. Skill pack
5. Eval pack
6. Provider adapters
7. Worker registry
8. Engine internals

That order keeps the project clean. Most creators should never need to edit the core engine at all.

## 1. Creator Profile

Copy:

```text
examples/creator_profile_template.md
```

Place your version in:

```text
creator_profiles/<your_profile>.md
```

Use the profile to define:

- audience
- mission
- taste
- voice
- proof standards
- anti-patterns
- topics you want to own

The creator profile should be stable. It should not describe one video; it should describe the person or brand making the videos.

## 2. Content Item

Copy:

```text
examples/content_item_template.md
```

Place your version in:

```text
content/<your_item>.md
```

The content item is the source of truth for one asset. It stores metadata, current stage, workflow, creator profile, and named sections.

Keep section names aligned with the workflow's `reads_sections` and `writes_sections`.

You can also create one with:

```bash
ocf new-item "Your Video Title" --raw-idea "The raw idea goes here."
```

## 3. Workflow Pack

Copy:

```text
examples/workflow_pack_template/
```

Place your version in:

```text
workflows/<your_workflow>/workflow.json
```

A stage should define:

- `name`
- `label`
- `agent_role`
- `description`
- `reads_sections`
- `writes_sections`
- `required_skills`
- `next_stage`
- optional `human_owned`
- optional `terminal`
- optional `allowed_capabilities`

The workflow is the map. It should describe how work moves, not the full instructions for doing the work.

## 4. Skill Pack

Skill packs live in:

```text
skill/<skill_pack>/<skill_name>/SKILL.md
```

Use skills to define how a stage thinks:

- purpose
- inputs
- outputs
- process
- quality bar
- constraints
- failure modes

The generic skill pack is intentionally broad. A serious creator should rewrite skill files until they reflect their actual taste, standards, and edge.

## 5. Eval Pack

Eval packs live in:

```text
evals/<workflow_or_pack>/<stage_name>.json
```

Use evals to define:

- required output sections
- policy checks
- rubric dimensions
- warning thresholds
- pass thresholds
- suggested next action

The rule-based eval runtime is not a replacement for human taste. It is a quality gate that catches obvious misses and creates consistent feedback.

## 6. Providers

Provider adapters live in:

```text
content_agent_framework/providers/
```

The current framework has provider infrastructure for:

- YouTube
- transcripts
- web search
- web fetch

YouTube Data API v3 has a concrete adapter shape. Other providers are intentionally stub-first so customizers can choose their own vendors.

Read `docs/PROVIDER_SETUP.md` before adding keys.

For guided setup from the CLI:

```bash
ocf provider-guide youtube
ocf doctor --providers
```

## 7. Workers

Generic worker baselines live in:

```text
content_agent_framework/workers.py
```

Current roles include:

- `research_ideation_agent`
- `validation_agent`
- `packaging_agent`
- `draft_direction_agent`
- `final_production_agent`

For public alpha, custom workers can be loaded through `ocf.toml` without editing framework core:

```python
from content_agent_framework.workers import BaseWorker
from content_agent_framework.contracts import WorkerResult

class MyWorker(BaseWorker):
    def __init__(self):
        super().__init__(role="my_agent")

    def run(self, packet):
        return WorkerResult(
            writes={"My Section": "Custom output"},
            summary="custom worker completed",
        )

def register_workers():
    return {"my_agent": MyWorker()}
```

Then set a workflow stage's `agent_role` to `my_agent`.

For a complete walkthrough, read `docs/CUSTOM_WORKER_TUTORIAL.md`.

## What Not To Customize First

Avoid starting with:

- core markdown parsing
- lock internals
- queue internals
- memory storage internals
- execution write-back internals

Those are framework concerns. Change them only when you are improving the engine for everyone.

## Good Customization Rule

If the change is about taste, voice, audience, content quality, stage sequence, or output format, customize profiles, skills, workflows, evals, and workers.

If the change is about loading, planning, execution, state transitions, lock enforcement, evidence storage, or memory storage, it probably belongs in the framework core.
