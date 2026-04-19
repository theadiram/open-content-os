# Customization Walkthrough

This walkthrough creates a separate creator system without editing the framework core.

If you want a complete opinionated example before creating your own, inspect:

```text
examples/creator_packs/real_problem_solver/
```

You can import it directly:

```bash
ocf import-pack examples/creator_packs/real_problem_solver ../my_problem_solver_system
```

## 1. Install The CLI

From the framework repository:

```bash
pip install -e .
```

This gives you the `ocf` command.

## 2. Create A New Project

```bash
ocf init ../my_content_system --name my_content_system
```

This creates:

- `ocf.toml`
- `content/first_item.md`
- `creator_profiles/generic_builder.md`
- `workflows/generic_longform/workflow.json`
- `skill/generic_longform/.../SKILL.md`
- `evals/generic_longform/*.json`

## 3. Check Health

```bash
ocf --project-root ../my_content_system doctor
```

Warnings about missing providers are normal until you add API keys. Errors are the things to fix.

## 4. Rewrite The Creator Profile

Open:

```text
../my_content_system/creator_profiles/generic_builder.md
```

Change:

- mission
- audience
- positioning
- voice
- taste
- proof standards
- anti-patterns
- topics to own

This is where the system starts becoming yours.

## 5. Create A Real Content Item

```bash
ocf --project-root ../my_content_system new-item "Solving One Real Workflow Problem" --raw-idea "Can I find one painful workflow problem, run a small experiment, and document what actually changes?"
```

Then inspect it:

```bash
ocf --project-root ../my_content_system status
ocf --project-root ../my_content_system plan content/solving_one_real_workflow_problem.md
```

## 6. Run The First Stage

```bash
ocf --project-root ../my_content_system run-stage content/solving_one_real_workflow_problem.md
```

This runs ideation and writes:

- `Research`
- `Idea Generation`
- run logs
- eval logs
- memory candidates
- evidence records if providers are configured

## 7. Keep Moving Until A Human Checkpoint

```bash
ocf --project-root ../my_content_system run-queue
```

The queue will continue through automated stages until it hits a human-owned checkpoint such as package review.

## 8. Review Packaging

When packaging is ready:

```bash
ocf --project-root ../my_content_system review-approve content/solving_one_real_workflow_problem.md --top-choices "1,2,3" --primary-choice "1" --note "best promise and visual direction"
```

If it needs revision:

```bash
ocf --project-root ../my_content_system review-revise content/solving_one_real_workflow_problem.md --note "make the proof path more concrete"
```

## 9. Customize Skills

Edit files inside:

```text
../my_content_system/skill/generic_longform/
```

Start with:

- `brand_context/SKILL.md`
- `idea_generation/SKILL.md`
- `idea_validation/SKILL.md`
- `packaging/SKILL.md`

Make these opinionated. Generic skills create generic systems.

## 10. Customize Evals

Edit:

```text
../my_content_system/evals/generic_longform/
```

Change rubric dimensions, keywords, and thresholds so the quality gates match your standards.

## 11. Add Providers

Set environment variables for providers you want:

```bash
export OCF_YOUTUBE_PROVIDER=youtube_data_api_v3
export OCF_YOUTUBE_API_KEY=<your-key>
```

Then run:

```bash
ocf --project-root ../my_content_system doctor
```

Provider warnings should disappear as you configure them.

## 12. Add A Custom Worker

Create:

```text
../my_content_system/my_workers.py
```

Example:

```python
from content_agent_framework.workers import BaseWorker
from content_agent_framework.contracts import WorkerResult

class MyValidationWorker(BaseWorker):
    def __init__(self):
        super().__init__(role="my_validation_agent")

    def run(self, packet):
        return WorkerResult(
            writes={"Validation": "My custom validation output."},
            summary="custom validation completed",
        )

def register_workers():
    return {"my_validation_agent": MyValidationWorker()}
```

Update `ocf.toml`:

```toml
[workers]
modules = ["my_workers.py"]
```

Then update the workflow stage:

```json
"agent_role": "my_validation_agent"
```

Run:

```bash
ocf --project-root ../my_content_system doctor
```

If the worker loads, the framework can use it without touching core.

## The Rule

Customize profiles, workflows, skills, evals, providers, and workers.

Avoid changing the engine unless you are improving framework behavior for everyone.
