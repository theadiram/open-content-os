# Custom Worker Tutorial

Custom workers let you replace one stage's behavior without editing framework core.

This is the safest way to make the framework more intelligent for your own content system.

## 1. Copy The Example Worker

Copy:

```text
examples/custom_workers/validation_worker_example.py
```

Into your project root:

```text
my_content_system/validation_worker_example.py
```

## 2. Register The Worker

Edit `ocf.toml`:

```toml
[workers]
modules = ["validation_worker_example.py"]
```

The module must expose `register_workers()` or `WORKER_REGISTRY`.

## 3. Point A Workflow Stage At It

Edit your workflow file:

```text
workflows/<workflow_name>/workflow.json
```

Change the validation stage:

```json
"agent_role": "example_validation_agent"
```

## 4. Run Doctor

```bash
ocf doctor
```

If the worker loads, `doctor` should show no unregistered-worker error.

## 5. Run The Stage

```bash
ocf run-stage content/your_item.md
```

The example worker writes the `Validation` section.

## Worker Contract

A worker receives an `ExecutionPacket` and returns either `WorkerResult` or a compatible dictionary.

Minimum useful return:

```python
from content_agent_framework.contracts import WorkerResult

return WorkerResult(
    writes={"Validation": "Your output"},
    summary="validation completed",
)
```

## Good Worker Design

- Read only the sections declared by the workflow stage.
- Write only the sections declared by the workflow stage.
- Return clear warnings when confidence is low.
- Keep vendor/API calls inside providers when possible.
- Keep creator taste in skills and profiles, not hardcoded into framework core.

