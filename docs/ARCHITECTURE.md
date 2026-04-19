# Architecture

Open Content Framework is a local content operating system.

It keeps the engine separate from the creator-specific system.

## System Flow

```mermaid
flowchart TD
  A["Markdown content item"] --> B["Coordinator / planner"]
  B --> C["Stage executor"]
  C --> D["Worker"]
  D --> E["Eval runtime"]
  E --> F["Lock enforcement"]
  F --> G["Markdown write-back"]
  G --> H["Run logs"]
  G --> I["Memory candidates"]
  D --> J["Provider toolbox"]
  J --> K["Evidence store"]
  L["Human review"] --> G
```

## Main Pieces

The project is built around these pieces:

- `ProjectConfig`: loads `ocf.toml` defaults, paths, runtime folders, and custom worker modules.
- `FrameworkProject`: discovers workflows, profiles, skills, evals, and content items.
- `WorkflowOrchestrator`: reads an item and decides what should happen next.
- `StageExecutor`: builds the packet, runs the worker, evaluates output, enforces locks, and writes artifacts.
- `DEFAULT_WORKER_REGISTRY`: maps agent roles to worker functions.
- `EvaluationEngine`: runs contract, policy, and rubric checks.
- `ReviewController`: handles approve, revise, reject, skip, and human completion.
- `LockController`: protects approved or human-owned sections.
- `QueueRunner`: processes many eligible items.
- `MemoryController`: stores candidates, promotions, rejections, and reusable lessons.
- `ProviderRegistry`: exposes permissioned external capabilities to workers.
- `EvidenceStore`: records provider calls as inspectable evidence.

## Project Config

`ocf.toml` is the control panel for a local project.

It defines:

- project defaults
- project paths
- runtime paths
- custom worker modules

The engine still works without `ocf.toml` by using built-in defaults, but public projects should include it.

## Content Item Model

A content item is a markdown file with frontmatter:

```yaml
---
id: example_item
title: Example Item
workflow: generic_longform
creator_profile: generic_builder
current_stage: ideation
status: active
human_review_required: false
priority: normal
---
```

The body is split into named markdown sections. Workflow stages read and write these sections by name.

## Stage Lifecycle

An automated stage follows this lifecycle:

1. Load content item.
2. Load workflow stage.
3. Load creator profile.
4. Load required skills.
5. Retrieve relevant memory.
6. Build a worker input packet.
7. Build a toolbox with only allowed capabilities.
8. Run the worker.
9. Parse worker output.
10. Evaluate contract, policy, and rubric rules.
11. Enforce locked-section rules.
12. Write outputs back to markdown.
13. Update metadata and current stage.
14. Write detailed run and eval logs.
15. Create memory candidates when useful.

Human-owned stages are different. They block automation until a human review action moves the item forward.

## State Control

Important state lives in content item frontmatter:

- `current_stage`
- `status`
- `human_review_required`
- `approved_stages`
- `rejected_stages`
- `revision_counts`
- `locked_sections`

Detailed records live in separate folders:

- `runs/`
- `reviews/`
- `locks/`
- `queue_runs/`
- `eval_runs/`
- `memory/`
- `evidence/`

This gives the content item a readable summary while preserving full traceability outside the main markdown file.

## Worker Packet

Workers receive a structured packet containing:

- content item metadata
- current stage spec
- sections the stage reads
- creator profile
- required skill templates
- relevant memory
- allowed tool capabilities
- recent review or revision context when relevant

Workers should return structured artifacts for the sections they own. They should not rewrite unrelated sections.

## Custom Workers

The default registry is extended through `ocf.toml`:

```toml
[workers]
modules = ["my_workers.py"]
```

Each module can expose `register_workers()` or `WORKER_REGISTRY`.

This lets custom projects replace stage behavior without editing framework core.

## Human Review

Human review supports:

- approve
- revise
- reject
- complete human-owned stage
- skip to stage

Reviews write detailed records and short summaries back into the content item. Revision and rejection can archive previous artifacts so the system does not silently lose decision history.

## Lock Enforcement

Locks prevent automated workers from overwriting protected sections.

Typical locked sections include:

- human-approved package decisions
- human-written draft sections
- final approved production sections

Autonomous mode can override some locks by design, but the default assumption is that human decisions should not be silently overwritten.

## Provider Access

Workers do not get unlimited tools.

Each stage can declare `allowed_capabilities`. The registry builds a stage-specific toolbox, and every provider call is written to `evidence/`.

This matters because research-heavy stages need external data, but writing and packaging stages often should work from the existing evidence instead of making uncontrolled calls.

## Memory

Memory is intentionally conservative.

The framework writes candidates automatically, but promotion is controlled. This prevents one bad run from becoming permanent guidance.

Memory types:

- `creator_memory`
- `workflow_memory`
- `content_item_memory`
- `pattern_memory`

Memory is injected back into future worker packets as guidance, not as hidden state.
