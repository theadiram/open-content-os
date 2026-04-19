# Getting Started

This guide takes you from a fresh clone to the first working framework loop.

## 1. Check The Project

From the project root:

```bash
pip install -e .
python3 -m unittest discover -s tests -q
```

If tests pass, the engine, generic workers, eval runtime, memory runtime, lock runtime, queue runner, and provider registry are wired correctly.

If your environment blocks build isolation during install, use:

```bash
pip install -e . --no-build-isolation
```

## 2. Discover What Exists

```bash
ocf doctor
ocf run-demo
ocf list-workflows
ocf list-profiles
ocf list-skill-packs
ocf list-eval-packs
ocf list-providers
ocf list-capabilities
ocf list-content
```

These commands should show the included `generic_longform` workflow, `generic_builder` profile, generic skill pack, eval pack, provider families, and demo content item.

## 3. Inspect The Demo Item

```bash
ocf inspect-item content/demo_longform_item.md
ocf plan content/demo_longform_item.md
```

The plan command tells you:

- current stage
- worker role
- required sections
- output sections
- required skills
- blockers, if any

## 4. Run One Stage

```bash
ocf run-stage content/demo_longform_item.md
```

The executor will:

- build a worker input packet from the content item, workflow, creator profile, skills, evals, memory, and allowed tools
- run the current worker
- evaluate the output
- enforce locks
- write sections back into the content item
- update metadata and run logs
- create memory candidates when useful

After the run, open `content/demo_longform_item.md` and inspect the new sections.

## 5. Run Until A Human Checkpoint

```bash
ocf run-queue
```

The queue runner scans content items, sorts runnable work, and keeps an item moving through automated stages until it hits a human-owned stage, a failed stage, a blocked item, or a terminal state.

## 6. Handle Human Review

At packaging review:

```bash
ocf review-approve content/demo_longform_item.md --top-choices "1,2,3" --primary-choice "1" --note "best package direction"
```

If the work needs revision:

```bash
ocf review-revise content/demo_longform_item.md --note "make the angle more specific and evidence-backed"
```

If the idea should stop:

```bash
ocf review-reject content/demo_longform_item.md --note "not strong enough for this workflow"
```

For human writing:

```bash
ocf complete-human-stage content/demo_longform_item.md --note "draft written"
```

## 7. Understand Runtime Folders

The framework writes operational artifacts to ignored folders:

- `runs/`: detailed execution logs
- `reviews/`: human review records
- `locks/`: lock and unlock history
- `queue_runs/`: queue batch reports
- `eval_runs/`: eval reports
- `memory/`: memory candidates and promoted lessons
- `evidence/`: external provider call evidence

These folders are intentionally local runtime state. They should not be committed by default.

## 8. Create Your First Item

Copy `examples/content_item_template.md` into `content/`, give it a unique `id`, write a real raw idea, and run:

```bash
ocf new-item "Your Item Title" --raw-idea "Write the real raw idea here."
ocf plan content/your_item_title.md
ocf run-stage content/your_item_title.md
```

From there, the workflow becomes a loop: run, inspect, review, revise, and improve the system.

## 9. Initialize A Separate Project

To create a new creator system outside this repo:

```bash
ocf init ../my_content_system
ocf --project-root ../my_content_system doctor
ocf --project-root ../my_content_system status
```

This creates `ocf.toml`, a creator profile, workflow pack, skill pack, eval pack, and a first content item.

## 10. Import An Example Creator Pack

To start from the complete real-problem-solver pack:

```bash
ocf import-pack examples/creator_packs/real_problem_solver ../my_problem_solver_system
ocf --project-root ../my_problem_solver_system doctor
ocf --project-root ../my_problem_solver_system status --details
```
