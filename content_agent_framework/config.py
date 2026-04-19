"""Project configuration for Open Content Framework."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Mapping, Sequence

try:
    import tomllib  # type: ignore[attr-defined]
except ModuleNotFoundError:  # pragma: no cover - exercised on Python < 3.11
    tomllib = None


CONFIG_FILE_NAME = "ocf.toml"


@dataclass(frozen=True)
class ProjectDefaults:
    """Default identifiers used when creating new framework artifacts."""

    name: str = "open_content_framework"
    default_workflow: str = "generic_longform"
    default_creator_profile: str = "generic_builder"
    default_skill_pack: str = "generic_longform"
    default_eval_pack: str = "generic_longform"


@dataclass(frozen=True)
class PathSettings:
    """Relative project paths used by the framework."""

    content: str = "content"
    creator_profiles: str = "creator_profiles"
    workflows: str = "workflows"
    skills: str = "skill"
    evals: str = "evals"
    examples: str = "examples"


@dataclass(frozen=True)
class RuntimeSettings:
    """Relative paths for generated runtime artifacts."""

    runs: str = "runs"
    reviews: str = "reviews"
    locks: str = "locks"
    queue_runs: str = "queue_runs"
    eval_runs: str = "eval_runs"
    memory: str = "memory"
    evidence: str = "evidence"


@dataclass(frozen=True)
class WorkerSettings:
    """Custom worker modules loaded on top of the default registry."""

    modules: Sequence[str] = ()


@dataclass(frozen=True)
class ProjectConfig:
    """Central project manifest loaded from `ocf.toml` when present."""

    root: Path
    path: Path
    project: ProjectDefaults = ProjectDefaults()
    paths: PathSettings = PathSettings()
    runtime: RuntimeSettings = RuntimeSettings()
    workers: WorkerSettings = WorkerSettings()

    @classmethod
    def load(cls, root) -> "ProjectConfig":
        root_path = Path(root).resolve()
        config_path = root_path / CONFIG_FILE_NAME
        if not config_path.exists():
            return cls(root=root_path, path=config_path)
        payload = load_toml(config_path)
        return cls(
            root=root_path,
            path=config_path,
            project=ProjectDefaults(**pick_keys(payload.get("project", {}), ProjectDefaults())),
            paths=PathSettings(**pick_keys(payload.get("paths", {}), PathSettings())),
            runtime=RuntimeSettings(**pick_keys(payload.get("runtime", {}), RuntimeSettings())),
            workers=WorkerSettings(**pick_keys(payload.get("workers", {}), WorkerSettings())),
        )

    def resolve_path(self, relative_path: str) -> Path:
        return (self.root / relative_path).resolve()

    def project_path(self, name: str) -> Path:
        return self.resolve_path(str(getattr(self.paths, name)))

    def runtime_path(self, name: str) -> Path:
        return self.resolve_path(str(getattr(self.runtime, name)))


def pick_keys(raw: Mapping[str, object], defaults) -> Dict[str, object]:
    if not isinstance(raw, Mapping):
        return {}
    allowed = defaults.__dataclass_fields__.keys()
    return {key: raw[key] for key in allowed if key in raw}


def load_toml(path: Path) -> Dict[str, object]:
    if tomllib is not None:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    return parse_minimal_toml(path.read_text(encoding="utf-8"))


def parse_minimal_toml(text: str) -> Dict[str, object]:
    """Parse the tiny TOML subset used by the default config on Python 3.9/3.10."""

    payload: Dict[str, object] = {}
    current: Dict[str, object] = payload
    for raw_line in text.splitlines():
        line = strip_comment(raw_line).strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            section_name = line[1:-1].strip()
            section: Dict[str, object] = {}
            payload[section_name] = section
            current = section
            continue
        if "=" not in line:
            continue
        key, raw_value = line.split("=", 1)
        current[key.strip()] = parse_toml_value(raw_value.strip())
    return payload


def strip_comment(line: str) -> str:
    in_string = False
    quote_char = ""
    for index, char in enumerate(line):
        if char in {"'", '"'} and (index == 0 or line[index - 1] != "\\"):
            if not in_string:
                in_string = True
                quote_char = char
            elif quote_char == char:
                in_string = False
        if char == "#" and not in_string:
            return line[:index]
    return line


def parse_toml_value(value: str):
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [parse_toml_value(part.strip()) for part in inner.split(",")]
    if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
        return value[1:-1]
    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if value.isdigit():
        return int(value)
    return value
