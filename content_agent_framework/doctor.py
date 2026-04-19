"""Project health checks for Open Content Framework."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Sequence

from .config import CONFIG_FILE_NAME, ProjectConfig
from .contracts import normalize_key
from .orchestrator import WorkflowOrchestrator
from .project import FrameworkProject, load_content_item
from .tooling import ProviderRegistry
from .worker_loading import build_worker_registry


@dataclass(frozen=True)
class DoctorReport:
    root: Path
    errors: Sequence[str] = field(default_factory=tuple)
    warnings: Sequence[str] = field(default_factory=tuple)
    checks: Sequence[str] = field(default_factory=tuple)

    @property
    def ok(self) -> bool:
        return not self.errors

    def render_lines(self) -> Sequence[str]:
        lines = [
            "project_root: {0}".format(self.root),
            "ok: {0}".format("true" if self.ok else "false"),
        ]
        if self.checks:
            lines.append("checks:")
            lines.extend("- {0}".format(check) for check in self.checks)
        if self.warnings:
            lines.append("warnings:")
            lines.extend("- {0}".format(warning) for warning in self.warnings)
        if self.errors:
            lines.append("errors:")
            lines.extend("- {0}".format(error) for error in self.errors)
        return lines


def run_doctor(root) -> DoctorReport:
    root_path = Path(root).resolve()
    errors: list[str] = []
    warnings: list[str] = []
    checks: list[str] = []

    if not root_path.exists():
        return DoctorReport(root=root_path, errors=("project root does not exist",))

    config = ProjectConfig.load(root_path)
    if not config.path.exists():
        warnings.append("{0} not found; using built-in defaults".format(CONFIG_FILE_NAME))
    else:
        checks.append("loaded {0}".format(config.path.relative_to(root_path)))

    for label in ("content", "creator_profiles", "workflows", "skills", "evals"):
        path = config.project_path(label)
        if path.exists():
            checks.append("found {0}/".format(path.relative_to(root_path)))
        else:
            errors.append("missing required directory: {0}".format(path.relative_to(root_path)))

    check_raw_schema_files(config, errors, warnings, checks)

    project = None
    try:
        project = FrameworkProject.load(root_path)
        checks.append("project loader completed")
    except Exception as exc:  # pragma: no cover - defensive path
        errors.append("project loader failed: {0}".format(exc))

    worker_registry = {}
    try:
        worker_registry = dict(build_worker_registry(root_path, config))
        checks.append("loaded {0} worker role(s)".format(len(worker_registry)))
    except Exception as exc:
        errors.append("worker registry failed: {0}".format(exc))

    if project is not None:
        check_workflows(project, worker_registry, errors, warnings, checks)
        check_content_items(project, errors, warnings, checks)
        check_providers(project, warnings, checks)

    return DoctorReport(root=root_path, errors=tuple(errors), warnings=tuple(warnings), checks=tuple(checks))


def check_raw_schema_files(config: ProjectConfig, errors, warnings, checks) -> None:
    """Validate workflow/eval JSON enough to give actionable customization errors."""

    workflows_dir = config.project_path("workflows")
    if workflows_dir.exists():
        workflow_paths = sorted(workflows_dir.rglob("workflow.json"))
        if workflow_paths:
            for path in workflow_paths:
                payload = load_json_for_doctor(path, config.root, errors)
                if payload is not None:
                    validate_workflow_payload(path, payload, config.root, errors, warnings, checks)
        else:
            warnings.append("no workflow.json files found in {0}".format(workflows_dir.relative_to(config.root)))

    evals_dir = config.project_path("evals")
    if evals_dir.exists():
        eval_paths = sorted(evals_dir.rglob("*.json"))
        if eval_paths:
            for path in eval_paths:
                payload = load_json_for_doctor(path, config.root, errors)
                if payload is not None:
                    validate_eval_payload(path, payload, config.root, errors, warnings, checks)
        else:
            warnings.append("no eval JSON files found in {0}".format(evals_dir.relative_to(config.root)))


def load_json_for_doctor(path: Path, root: Path, errors):
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append("{0}: invalid JSON: {1}".format(path.relative_to(root), exc))
        return None
    except OSError as exc:
        errors.append("{0}: could not read JSON: {1}".format(path.relative_to(root), exc))
        return None
    if not isinstance(payload, dict):
        errors.append("{0}: JSON root must be an object".format(path.relative_to(root)))
        return None
    return payload


def validate_workflow_payload(path: Path, payload: Mapping[str, object], root: Path, errors, warnings, checks) -> None:
    rel = path.relative_to(root)
    required = ("name", "entry_stage", "skill_pack", "stages")
    for key in required:
        if key not in payload:
            errors.append("{0}: workflow missing required key `{1}`".format(rel, key))

    stages = payload.get("stages")
    if not isinstance(stages, list):
        errors.append("{0}: workflow `stages` must be a list".format(rel))
        return
    if not stages:
        errors.append("{0}: workflow must define at least one stage".format(rel))
        return

    stage_names = []
    normalized_stage_names = []
    for index, raw_stage in enumerate(stages):
        label = "stage[{0}]".format(index)
        if not isinstance(raw_stage, dict):
            errors.append("{0}: {1} must be an object".format(rel, label))
            continue
        stage_name = raw_stage.get("name")
        if not isinstance(stage_name, str) or not stage_name.strip():
            errors.append("{0}: {1} missing non-empty `name`".format(rel, label))
            continue
        normalized_stage_name = normalize_key(stage_name)
        if normalized_stage_name in normalized_stage_names:
            errors.append("{0}: duplicate stage name `{1}`".format(rel, stage_name))
        stage_names.append(stage_name)
        normalized_stage_names.append(normalized_stage_name)

        for key in ("agent_role", "reads_sections", "writes_sections"):
            if key not in raw_stage:
                errors.append("{0}: stage `{1}` missing required key `{2}`".format(rel, stage_name, key))
        for list_key in ("reads_sections", "writes_sections", "required_skills", "allowed_capabilities"):
            if list_key in raw_stage and not is_string_list(raw_stage[list_key]):
                errors.append("{0}: stage `{1}` `{2}` must be a list of strings".format(rel, stage_name, list_key))
        for bool_key in ("human_owned", "terminal"):
            if bool_key in raw_stage and not isinstance(raw_stage[bool_key], bool):
                errors.append("{0}: stage `{1}` `{2}` must be true or false".format(rel, stage_name, bool_key))

    entry_stage = payload.get("entry_stage")
    if isinstance(entry_stage, str) and normalized_stage_names and normalize_key(entry_stage) not in normalized_stage_names:
        errors.append("{0}: entry_stage `{1}` does not match any stage name".format(rel, entry_stage))

    for raw_stage in stages:
        if not isinstance(raw_stage, dict):
            continue
        stage_name = raw_stage.get("name")
        next_stage = raw_stage.get("next_stage")
        if isinstance(stage_name, str) and next_stage and normalize_key(str(next_stage)) not in normalized_stage_names:
            errors.append("{0}: stage `{1}` next_stage `{2}` does not exist".format(rel, stage_name, next_stage))
    checks.append("validated workflow schema `{0}`".format(rel))


def validate_eval_payload(path: Path, payload: Mapping[str, object], root: Path, errors, warnings, checks) -> None:
    rel = path.relative_to(root)
    stage = payload.get("stage")
    if not isinstance(stage, str) or not stage.strip():
        errors.append("{0}: eval missing non-empty `stage`".format(rel))

    threshold = payload.get("rubric_threshold", payload.get("pass_threshold", 70))
    if not isinstance(threshold, int) or threshold < 0 or threshold > 100:
        errors.append("{0}: eval threshold must be an integer from 0 to 100".format(rel))

    dimensions = payload.get("dimensions", payload.get("rubric", []))
    if dimensions is None:
        dimensions = []
    if not isinstance(dimensions, list):
        errors.append("{0}: eval dimensions/rubric must be a list".format(rel))
        return
    if not dimensions:
        warnings.append("{0}: eval has no rubric dimensions".format(rel))
    total_weight = 0
    for index, dimension in enumerate(dimensions):
        label = "dimension[{0}]".format(index)
        if not isinstance(dimension, dict):
            errors.append("{0}: {1} must be an object".format(rel, label))
            continue
        if not isinstance(dimension.get("name"), str) or not str(dimension.get("name", "")).strip():
            errors.append("{0}: {1} missing non-empty `name`".format(rel, label))
        weight = dimension.get("weight", 25)
        if not isinstance(weight, int) or weight <= 0:
            errors.append("{0}: {1} weight must be a positive integer".format(rel, label))
        else:
            total_weight += weight
    if dimensions and total_weight != 100:
        warnings.append("{0}: rubric weights total {1}, expected 100".format(rel, total_weight))
    checks.append("validated eval schema `{0}`".format(rel))


def is_string_list(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def check_workflows(project: FrameworkProject, worker_registry, errors, warnings, checks) -> None:
    if not project.workflows:
        errors.append("no workflows found")
        return

    for workflow in project.list_workflows():
        checks.append("workflow `{0}` has {1} stage(s)".format(workflow.name, len(workflow.stages)))
        if workflow.entry_stage not in workflow.stages:
            errors.append("workflow `{0}` entry_stage `{1}` does not exist".format(workflow.name, workflow.entry_stage))
        if workflow.skill_pack not in project.skill_packs:
            errors.append("workflow `{0}` references missing skill pack `{1}`".format(workflow.name, workflow.skill_pack))
            skill_pack = None
        else:
            skill_pack = project.skill_packs[workflow.skill_pack]
        if workflow.eval_pack not in project.eval_packs:
            warnings.append("workflow `{0}` references missing eval pack `{1}`".format(workflow.name, workflow.eval_pack))
            eval_pack = None
        else:
            eval_pack = project.eval_packs[workflow.eval_pack]

        for stage in workflow.stages.values():
            if stage.next_stage and stage.next_stage not in workflow.stages:
                errors.append(
                    "workflow `{0}` stage `{1}` points to missing next_stage `{2}`".format(
                        workflow.name, stage.name, stage.next_stage
                    )
                )
            if not stage.human_owned and not stage.terminal and stage.agent_role not in worker_registry:
                errors.append(
                    "workflow `{0}` stage `{1}` uses unregistered worker `{2}`".format(
                        workflow.name, stage.name, stage.agent_role
                    )
                )
            if skill_pack is not None:
                for skill_id in stage.required_skills:
                    if skill_id not in skill_pack.templates:
                        errors.append(
                            "stage `{0}` requires missing skill `{1}` in pack `{2}`".format(
                                stage.name, skill_id, skill_pack.name
                            )
                        )
            if eval_pack is not None and stage.name not in eval_pack.definitions and not stage.terminal:
                warnings.append("stage `{0}` has no eval definition in pack `{1}`".format(stage.name, eval_pack.name))


def check_content_items(project: FrameworkProject, errors, warnings, checks) -> None:
    content_dir = project.config.project_path("content")
    if not content_dir.exists():
        return
    paths = sorted(content_dir.glob("*.md"))
    if not paths:
        warnings.append("no content items found in {0}".format(content_dir.relative_to(project.root)))
        return

    orchestrator = WorkflowOrchestrator(project=project)
    for path in paths:
        try:
            item = load_content_item(path)
            checks.append("content item `{0}` loaded".format(path.relative_to(project.root)))
            if not item.workflow:
                errors.append("content item `{0}` missing workflow".format(path.relative_to(project.root)))
            elif item.workflow not in project.workflows:
                errors.append(
                    "content item `{0}` references missing workflow `{1}`".format(
                        path.relative_to(project.root), item.workflow
                    )
                )
            if not item.creator_profile:
                errors.append("content item `{0}` missing creator_profile".format(path.relative_to(project.root)))
            elif item.creator_profile not in project.creator_profiles:
                errors.append(
                    "content item `{0}` references missing creator_profile `{1}`".format(
                        path.relative_to(project.root), item.creator_profile
                    )
                )
            if item.workflow in project.workflows:
                workflow = project.require_workflow(item.workflow)
                if item.current_stage not in workflow.stages:
                    errors.append(
                        "content item `{0}` current_stage `{1}` does not exist in workflow `{2}`".format(
                            path.relative_to(project.root), item.current_stage, workflow.name
                        )
                    )
                else:
                    plan = orchestrator.plan_for_item(path)
                    if plan.blockers:
                        warnings.append(
                            "content item `{0}` is currently blocked: {1}".format(
                                path.relative_to(project.root), "; ".join(plan.blockers)
                            )
                        )
        except Exception as exc:
            errors.append("content item `{0}` failed to load: {1}".format(path.relative_to(project.root), exc))


def check_providers(project: FrameworkProject, warnings, checks) -> None:
    registry = ProviderRegistry.build_default()
    configured_count = 0
    missing = []
    for status in registry.list_providers():
        if status.configured:
            configured_count += 1
        else:
            missing.append(status.provider)
    checks.append("provider families discovered: {0}".format(len(registry.list_providers())))
    if missing:
        warnings.append("provider config missing for: {0}".format(", ".join(missing)))
    if configured_count:
        checks.append("{0} provider family/families configured".format(configured_count))

    declared_capabilities = set()
    for workflow in project.list_workflows():
        for stage in workflow.stages.values():
            declared_capabilities.update(stage.allowed_capabilities)
    known_capabilities = {capability.name for capability in registry.list_capabilities()}
    for capability in sorted(declared_capabilities - known_capabilities):
        warnings.append("workflow declares unknown provider capability `{0}`".format(capability))
