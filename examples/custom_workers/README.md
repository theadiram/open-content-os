# Custom Worker Example

This folder shows how to replace one worker role without editing framework core.

## Try It In A Project

Copy `validation_worker_example.py` into your project root, then add this to `ocf.toml`:

```toml
[workers]
modules = ["validation_worker_example.py"]
```

Then update a workflow stage:

```json
"agent_role": "example_validation_agent"
```

Run:

```bash
ocf doctor
ocf run-stage content/your_item.md
```

The worker returns a structured `Validation` section and can be used as a starting point for real custom logic.

