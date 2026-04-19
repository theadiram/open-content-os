"""Custom worker registry loading."""

from __future__ import annotations

import importlib
import importlib.util
import hashlib
from pathlib import Path
from types import ModuleType
from typing import Dict, Mapping, Optional

from .config import ProjectConfig
from .workers import DEFAULT_WORKER_REGISTRY, BaseWorker


def build_worker_registry(project_root, config: Optional[ProjectConfig] = None) -> Mapping[str, BaseWorker]:
    """Load default workers and merge any custom workers declared in `ocf.toml`."""

    root = Path(project_root).resolve()
    effective_config = config or ProjectConfig.load(root)
    registry: Dict[str, BaseWorker] = dict(DEFAULT_WORKER_REGISTRY)
    for module_ref in effective_config.workers.modules:
        module = load_worker_module(root, str(module_ref))
        registry.update(extract_worker_registry(module))
    return registry


def load_worker_module(project_root: Path, module_ref: str) -> ModuleType:
    """Load a worker module by import path or project-relative `.py` path."""

    if module_ref.endswith(".py") or "/" in module_ref:
        module_path = Path(module_ref)
        if not module_path.is_absolute():
            module_path = project_root / module_path
        module_path = module_path.resolve()
        if not module_path.exists():
            raise FileNotFoundError("custom worker module not found: {0}".format(module_path))
        module_hash = hashlib.sha1(str(module_path).encode("utf-8")).hexdigest()[:12]
        module_name = "ocf_custom_worker_{0}".format(module_hash)
        spec = importlib.util.spec_from_file_location(module_name, module_path)
        if spec is None or spec.loader is None:
            raise ImportError("could not load custom worker module: {0}".format(module_path))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    return importlib.import_module(module_ref)


def extract_worker_registry(module: ModuleType) -> Mapping[str, BaseWorker]:
    """Extract workers from a module using the supported public contract."""

    if hasattr(module, "register_workers"):
        workers = module.register_workers()
    elif hasattr(module, "WORKER_REGISTRY"):
        workers = module.WORKER_REGISTRY
    else:
        raise AttributeError(
            "custom worker module '{0}' must expose register_workers() or WORKER_REGISTRY".format(
                module.__name__
            )
        )

    if not isinstance(workers, Mapping):
        raise TypeError("custom worker registry from '{0}' must be a mapping".format(module.__name__))

    normalized: Dict[str, BaseWorker] = {}
    for role, worker in workers.items():
        if not hasattr(worker, "run"):
            raise TypeError("custom worker for role '{0}' must expose a run(packet) method".format(role))
        normalized[str(role)] = worker
    return normalized
