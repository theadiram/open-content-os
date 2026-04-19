"""Project loading for the generic framework scaffold."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Sequence

from .config import ProjectConfig
from .contracts import (
    ContentItem,
    CreatorProfile,
    EvalDimensionSpec,
    EvalPack,
    SkillPack,
    SkillTemplate,
    StageEvalDefinition,
    StageSpec,
    WorkflowDefinition,
    normalize_key,
    stage_from_metadata,
)
from .frontmatter import parse_markdown_document, parse_sections


@dataclass
class FrameworkProject:
    """Load workflows, profiles, and content items from a project root."""

    root: Path
    config: ProjectConfig
    workflows: Dict[str, WorkflowDefinition]
    creator_profiles: Dict[str, CreatorProfile]
    skill_packs: Dict[str, SkillPack]
    eval_packs: Dict[str, EvalPack]

    @classmethod
    def load(cls, root) -> "FrameworkProject":
        root_path = Path(root).resolve()
        config = ProjectConfig.load(root_path)
        workflows = load_workflows(config.project_path("workflows"))
        creator_profiles = load_creator_profiles(config.project_path("creator_profiles"))
        skill_packs = load_skill_packs(resolve_skill_root(root_path, config.paths.skills))
        eval_packs = load_eval_packs(config.project_path("evals"))
        return cls(
            root=root_path,
            config=config,
            workflows=workflows,
            creator_profiles=creator_profiles,
            skill_packs=skill_packs,
            eval_packs=eval_packs,
        )

    def require_workflow(self, workflow_name: str) -> WorkflowDefinition:
        normalized = normalize_key(workflow_name)
        if normalized not in self.workflows:
            raise KeyError("Unknown workflow '{0}'.".format(workflow_name))
        return self.workflows[normalized]

    def require_creator_profile(self, identifier: str) -> CreatorProfile:
        normalized = normalize_key(identifier)
        if normalized not in self.creator_profiles:
            raise KeyError("Unknown creator profile '{0}'.".format(identifier))
        return self.creator_profiles[normalized]

    def require_skill_pack(self, name: str) -> SkillPack:
        normalized = normalize_key(name)
        if normalized not in self.skill_packs:
            raise KeyError("Unknown skill pack '{0}'.".format(name))
        return self.skill_packs[normalized]

    def require_eval_pack(self, name: str) -> EvalPack:
        normalized = normalize_key(name)
        if normalized not in self.eval_packs:
            raise KeyError("Unknown eval pack '{0}'.".format(name))
        return self.eval_packs[normalized]

    def list_workflows(self) -> Sequence[WorkflowDefinition]:
        return [self.workflows[key] for key in sorted(self.workflows)]

    def list_creator_profiles(self) -> Sequence[CreatorProfile]:
        return [self.creator_profiles[key] for key in sorted(self.creator_profiles)]

    def list_skill_packs(self) -> Sequence[SkillPack]:
        return [self.skill_packs[key] for key in sorted(self.skill_packs)]

    def list_eval_packs(self) -> Sequence[EvalPack]:
        return [self.eval_packs[key] for key in sorted(self.eval_packs)]

    def list_content_items(self) -> Sequence[ContentItem]:
        items = []
        content_dir = self.config.project_path("content")
        if not content_dir.exists():
            return items
        for path in sorted(content_dir.glob("*.md")):
            items.append(load_content_item(path))
        return items


def load_workflows(workflows_dir: Path) -> Dict[str, WorkflowDefinition]:
    """Load workflow.json files from the workflows directory."""

    workflows = {}
    for path in sorted(workflows_dir.rglob("workflow.json")):
        workflow = load_workflow(path)
        workflows[workflow.name] = workflow
    return workflows


def resolve_skill_root(root_path: Path, configured_path: str = "skill") -> Path:
    """Support configured skill path plus the old `skill_packs/` path."""

    preferred = root_path / configured_path
    if preferred.exists():
        return preferred
    if configured_path == "skill":
        legacy = root_path / "skill_packs"
        if legacy.exists():
            return legacy
    return preferred


def load_workflow(path: Path) -> WorkflowDefinition:
    """Load one workflow definition from JSON."""

    payload = json.loads(path.read_text(encoding="utf-8"))
    stages = {}
    for raw_stage in payload.get("stages", []):
        stage = StageSpec(
            name=normalize_key(raw_stage["name"]),
            label=raw_stage.get("label", raw_stage["name"]),
            agent_role=raw_stage.get("agent_role", "unknown"),
            description=raw_stage.get("description", ""),
            reads_sections=tuple(raw_stage.get("reads_sections", [])),
            writes_sections=tuple(raw_stage.get("writes_sections", [])),
            required_skills=tuple(normalize_key(skill) for skill in raw_stage.get("required_skills", [])),
            allowed_capabilities=tuple(
                normalize_key(capability) for capability in raw_stage.get("allowed_capabilities", [])
            ),
            next_stage=normalize_key(raw_stage["next_stage"]) if raw_stage.get("next_stage") else None,
            human_owned=bool(raw_stage.get("human_owned", False)),
            terminal=bool(raw_stage.get("terminal", False)),
        )
        stages[stage.name] = stage

    return WorkflowDefinition(
        name=normalize_key(payload["name"]),
        description=payload.get("description", ""),
        entry_stage=normalize_key(payload["entry_stage"]),
        skill_pack=normalize_key(payload["skill_pack"]),
        eval_pack=normalize_key(payload.get("eval_pack", payload["name"])),
        stages=stages,
        path=path.resolve(),
    )


def load_creator_profiles(profiles_dir: Path) -> Dict[str, CreatorProfile]:
    """Load markdown creator profiles."""

    profiles = {}
    for path in sorted(profiles_dir.glob("*.md")):
        profile = load_creator_profile(path)
        profiles[profile.identifier] = profile
    return profiles


def load_creator_profile(path: Path) -> CreatorProfile:
    """Load one creator profile markdown file."""

    text = path.read_text(encoding="utf-8")
    metadata, body = parse_markdown_document(text)
    sections = parse_sections(body)
    identifier = normalize_key(str(metadata.get("id", path.stem)))
    title = str(metadata.get("title", identifier))
    return CreatorProfile(
        identifier=identifier,
        title=title,
        path=path.resolve(),
        metadata=metadata,
        sections=sections,
    )


def load_skill_packs(skill_packs_dir: Path) -> Dict[str, SkillPack]:
    """Load skill packs from subdirectories."""

    packs = {}
    if not skill_packs_dir.exists():
        return packs

    for directory in sorted(path for path in skill_packs_dir.iterdir() if path.is_dir()):
        pack = load_skill_pack(directory)
        packs[pack.name] = pack
    return packs


def load_skill_pack(directory: Path) -> SkillPack:
    """Load one skill pack directory."""

    templates = {}
    for child in sorted(directory.iterdir()):
        if not child.is_dir():
            continue
        skill_file = child / "SKILL.md"
        if not skill_file.exists():
            continue
        template = load_skill_template(skill_file)
        templates[template.identifier] = template
    return SkillPack(
        name=normalize_key(directory.name),
        path=directory.resolve(),
        templates=templates,
    )


def load_skill_template(path: Path) -> SkillTemplate:
    """Load one markdown skill template."""

    text = path.read_text(encoding="utf-8")
    metadata, body = parse_markdown_document(text)
    sections = parse_sections(body)
    identifier = normalize_key(str(metadata.get("id", path.stem)))
    title = str(metadata.get("title", identifier))
    return SkillTemplate(
        identifier=identifier,
        title=title,
        path=path.resolve(),
        metadata=metadata,
        sections=sections,
    )


def load_content_item(path: Path) -> ContentItem:
    """Load one markdown content item."""

    text = path.read_text(encoding="utf-8")
    metadata, body = parse_markdown_document(text)
    sections = parse_sections(body)
    identifier = normalize_key(str(metadata.get("id", path.stem)))
    title = str(metadata.get("title", identifier))
    workflow = normalize_key(str(metadata.get("workflow", "")))
    creator_profile = normalize_key(str(metadata.get("creator_profile", "")))
    current_stage = stage_from_metadata(metadata, "new")
    status = str(metadata.get("status", "active"))
    return ContentItem(
        identifier=identifier,
        title=title,
        path=path.resolve(),
        workflow=workflow,
        creator_profile=creator_profile,
        current_stage=current_stage,
        status=status,
        metadata=metadata,
        sections=sections,
    )


def load_eval_packs(evals_dir: Path) -> Dict[str, EvalPack]:
    """Load eval packs from subdirectories of `evals/`."""

    packs = {}
    if not evals_dir.exists():
        return packs

    for directory in sorted(path for path in evals_dir.iterdir() if path.is_dir()):
        pack = load_eval_pack(directory)
        packs[pack.name] = pack
    return packs


def load_eval_pack(directory: Path) -> EvalPack:
    """Load one eval pack directory of stage JSON files."""

    definitions = {}
    for path in sorted(directory.glob("*.json")):
        definition = load_stage_eval_definition(path)
        definitions[definition.stage_name] = definition
    return EvalPack(
        name=normalize_key(directory.name),
        path=directory.resolve(),
        definitions=definitions,
    )


def load_stage_eval_definition(path: Path) -> StageEvalDefinition:
    """Load one stage-specific eval definition."""

    payload = json.loads(path.read_text(encoding="utf-8"))
    raw_dimensions = payload.get("dimensions", payload.get("rubric", []))
    if raw_dimensions is None:
        raw_dimensions = []
    dimensions = [
        EvalDimensionSpec(
            name=normalize_key(raw_dimension["name"]),
            label=raw_dimension.get("label", raw_dimension["name"]),
            weight=int(raw_dimension.get("weight", 25)),
            keywords=tuple(str(value) for value in raw_dimension.get("keywords", [])),
            guidance=str(raw_dimension.get("guidance", raw_dimension.get("description", ""))).strip(),
        )
        for raw_dimension in raw_dimensions
    ]
    allow_warn_below_threshold = bool(payload.get("allow_warn_below_threshold", True))
    if "low_quality_blocks" in payload:
        allow_warn_below_threshold = not bool(payload["low_quality_blocks"])
    return StageEvalDefinition(
        stage_name=normalize_key(payload["stage"]),
        description=payload.get("description", ""),
        path=path.resolve(),
        artifact_sections=tuple(payload.get("artifact_sections", payload.get("required_sections", []))),
        rubric_threshold=int(payload.get("rubric_threshold", payload.get("pass_threshold", 70))),
        allow_warn_below_threshold=allow_warn_below_threshold,
        lightweight=bool(payload.get("lightweight", False)),
        dimensions=tuple(dimensions),
    )
