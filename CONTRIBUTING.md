# Contributing

This project works best when contributions keep the separation clear:

- framework core
- workflow packs
- skill packs
- eval packs
- provider adapters
- examples and docs

## Before Changing Core

Ask:

- Is this a generic engine behavior?
- Would multiple creators benefit from it?
- Can this be done in a workflow, skill, eval, provider, or worker instead?

If the answer is yes, avoid touching the core.

## Good Contributions

- clearer docs
- stronger templates
- new generic workflow packs
- better eval examples
- provider adapters with normalized outputs
- tests for state transitions and failure modes
- bug fixes in execution, review, locks, memory, queue, or parsing

## Test Command

Run:

```bash
python3 -m unittest discover -s tests -q
```

## Runtime Artifacts

Do not commit generated runtime state:

- `runs/`
- `reviews/`
- `locks/`
- `queue_runs/`
- `eval_runs/`
- `memory/`
- `evidence/`

Those folders are for local operation and debugging.

