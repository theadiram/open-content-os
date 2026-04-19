"""Project scaffolding commands for the public CLI."""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from .config import ProjectConfig
from .execution import StageExecutor
from .frontmatter import render_markdown_document
from .orchestrator import WorkflowOrchestrator
from .project import FrameworkProject


DEFAULT_SKILLS = (
    "brand_context",
    "research",
    "idea_generation",
    "idea_validation",
    "packaging",
    "draft_direction",
    "final_production",
)

PACK_COPY_IGNORE_NAMES = {
    ".git",
    ".env",
    "__pycache__",
    ".pytest_cache",
    "runs",
    "reviews",
    "locks",
    "queue_runs",
    "eval_runs",
    "memory",
    "evidence",
    "build",
    "dist",
}


@dataclass(frozen=True)
class CommandReport:
    command: str
    success: bool
    created: Sequence[Path] = field(default_factory=tuple)
    skipped: Sequence[Path] = field(default_factory=tuple)
    notes: Sequence[str] = field(default_factory=tuple)
    errors: Sequence[str] = field(default_factory=tuple)

    def render_lines(self) -> Sequence[str]:
        lines = [
            "command: {0}".format(self.command),
            "success: {0}".format("true" if self.success else "false"),
        ]
        if self.created:
            lines.append("created:")
            lines.extend("- {0}".format(path) for path in self.created)
        if self.skipped:
            lines.append("skipped:")
            lines.extend("- {0}".format(path) for path in self.skipped)
        if self.notes:
            lines.append("notes:")
            lines.extend("- {0}".format(note) for note in self.notes)
        if self.errors:
            lines.append("errors:")
            lines.extend("- {0}".format(error) for error in self.errors)
        return lines


def init_project(
    root,
    name: str = "open_content_framework_project",
    workflow: str = "generic_longform",
    profile: str = "generic_builder",
    skill_pack: str = "generic_longform",
    force: bool = False,
) -> CommandReport:
    """Create a new local-first framework project without overwriting by default."""

    root_path = Path(root).resolve()
    root_path.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    skipped: list[Path] = []
    errors: list[str] = []

    config = ProjectConfig.load(root_path)
    paths_to_create = [
        root_path / config.paths.content,
        root_path / config.paths.creator_profiles,
        root_path / config.paths.workflows / workflow,
        root_path / config.paths.skills / skill_pack,
        root_path / config.paths.evals / workflow,
    ]
    for directory in paths_to_create:
        directory.mkdir(parents=True, exist_ok=True)

    write_if_allowed(
        root_path / "ocf.toml",
        render_config(name=name, workflow=workflow, profile=profile, skill_pack=skill_pack),
        created,
        skipped,
        errors,
        force=force,
    )
    write_if_allowed(
        root_path / config.paths.creator_profiles / "{0}.md".format(profile),
        render_creator_profile(profile),
        created,
        skipped,
        errors,
        force=force,
    )
    write_if_allowed(
        root_path / config.paths.workflows / workflow / "workflow.json",
        render_workflow_json(workflow=workflow, skill_pack=skill_pack),
        created,
        skipped,
        errors,
        force=force,
    )
    for skill_name in DEFAULT_SKILLS:
        write_if_allowed(
            root_path / config.paths.skills / skill_pack / skill_name / "SKILL.md",
            render_skill(skill_name),
            created,
            skipped,
            errors,
            force=force,
        )
    for stage_name in (
        "ideation",
        "validation",
        "packaging",
        "package_review",
        "draft_direction",
        "human_writing",
        "final_production",
        "final_review",
    ):
        write_if_allowed(
            root_path / config.paths.evals / workflow / "{0}.json".format(stage_name),
            render_eval_json(stage_name),
            created,
            skipped,
            errors,
            force=force,
        )
    write_if_allowed(
        root_path / config.paths.content / "first_item.md",
        render_content_item(
            item_id="first_item",
            title="First Content Item",
            workflow=workflow,
            profile=profile,
            raw_idea="Write the first real idea you want this content system to help develop.",
        ),
        created,
        skipped,
        errors,
        force=force,
    )

    return CommandReport(
        command="init",
        success=not errors,
        created=tuple(created),
        skipped=tuple(skipped),
        errors=tuple(errors),
        notes=(
            "project initialized at {0}".format(root_path),
            "run `ocf --project-root {0} doctor` next".format(root_path),
        ),
    )


def create_content_item(
    root,
    title: str,
    item_id: str = "",
    raw_idea: str = "",
    workflow: str = "",
    profile: str = "",
    priority: str = "normal",
    force: bool = False,
) -> CommandReport:
    """Create a new markdown content item from config defaults."""

    root_path = Path(root).resolve()
    config = ProjectConfig.load(root_path)
    effective_id = normalize_file_id(item_id or title)
    effective_workflow = workflow or config.project.default_workflow
    effective_profile = profile or config.project.default_creator_profile
    content_dir = root_path / config.paths.content
    content_dir.mkdir(parents=True, exist_ok=True)
    target = content_dir / "{0}.md".format(effective_id)
    created: list[Path] = []
    skipped: list[Path] = []
    errors: list[str] = []
    write_if_allowed(
        target,
        render_content_item(
            item_id=effective_id,
            title=title,
            workflow=effective_workflow,
            profile=effective_profile,
            raw_idea=raw_idea or "Write the raw idea here.",
            priority=priority,
        ),
        created,
        skipped,
        errors,
        force=force,
    )
    return CommandReport(
        command="new-item",
        success=not errors,
        created=tuple(created),
        skipped=tuple(skipped),
        errors=tuple(errors),
        notes=("content item: {0}".format(target),),
    )


def project_status(root, detailed: bool = False) -> CommandReport:
    """Return a compact status report for content items."""

    project = FrameworkProject.load(root)
    notes = []
    orchestrator = WorkflowOrchestrator(project=project)
    for item in project.list_content_items():
        relative_path = item.path.relative_to(project.root)
        if not detailed:
            notes.append(
                "{0}: stage={1}, status={2}, human_review_required={3}, last_run={4}".format(
                    relative_path,
                    item.current_stage,
                    item.status,
                    item.metadata.get("human_review_required", False),
                    item.metadata.get("last_run_at", "never"),
                )
            )
            continue

        try:
            plan = orchestrator.plan_for_item(item.path)
            blockers = "; ".join(plan.blockers) if plan.blockers else "none"
            next_action = "human review required" if plan.human_owned else "run-stage"
            if plan.blockers:
                next_action = "clear blockers"
            elif plan.next_stage:
                next_action = "{0}, then {1}".format(next_action, plan.next_stage)
            eval_summary = "{0} {1}".format(
                item.metadata.get("last_eval_verdict", "none"),
                item.metadata.get("last_eval_score", ""),
            ).strip()
            notes.append(
                "\n".join(
                    [
                        "{0}".format(relative_path),
                        "  title: {0}".format(item.title),
                        "  workflow: {0}".format(item.workflow),
                        "  stage: {0}".format(item.current_stage),
                        "  status: {0}".format(item.status),
                        "  human_review_required: {0}".format(item.metadata.get("human_review_required", False)),
                        "  agent_role: {0}".format(plan.agent_role),
                        "  next_stage: {0}".format(plan.next_stage or "none"),
                        "  blockers: {0}".format(blockers),
                        "  last_run_at: {0}".format(item.metadata.get("last_run_at", "never")),
                        "  last_eval: {0}".format(eval_summary),
                        "  next_action: {0}".format(next_action),
                    ]
                )
            )
        except Exception as exc:
            notes.append("{0}: status failed: {1}".format(relative_path, exc))
    if not notes:
        notes.append("no content items found")
    return CommandReport(command="status", success=True, notes=tuple(notes))


def import_pack(source_dir, target_dir, force: bool = False) -> CommandReport:
    """Copy a creator/framework pack directory into a target project directory."""

    source = Path(source_dir).resolve()
    target = Path(target_dir).resolve()
    created: list[Path] = []
    skipped: list[Path] = []
    errors: list[str] = []
    if not source.exists() or not source.is_dir():
        return CommandReport(
            command="import-pack",
            success=False,
            errors=("source pack directory does not exist: {0}".format(source),),
        )
    validation_errors = validate_pack_source(source)
    if validation_errors:
        return CommandReport(
            command="import-pack",
            success=False,
            errors=tuple(validation_errors),
        )
    if target == source or path_is_relative_to(target, source):
        return CommandReport(
            command="import-pack",
            success=False,
            errors=("target directory cannot be the source pack or live inside it: {0}".format(target),),
        )

    target.mkdir(parents=True, exist_ok=True)
    copy_tree_contents(source, target, created, skipped, errors, force=force)
    return CommandReport(
        command="import-pack",
        success=not errors,
        created=tuple(created),
        skipped=tuple(skipped),
        errors=tuple(errors),
        notes=(
            "imported pack from {0}".format(source),
            "target project: {0}".format(target),
            "run `ocf --project-root {0} doctor` next".format(target),
        ),
    )


def export_pack(root, target_dir, include_content: bool = False, force: bool = False) -> CommandReport:
    """Export the customizable project layer into a shareable pack directory."""

    root_path = Path(root).resolve()
    target = Path(target_dir).resolve()
    config = ProjectConfig.load(root_path)
    created: list[Path] = []
    skipped: list[Path] = []
    errors: list[str] = []

    if not root_path.exists():
        return CommandReport(command="export-pack", success=False, errors=("project root does not exist",))
    if target == root_path or path_is_relative_to(target, root_path):
        return CommandReport(
            command="export-pack",
            success=False,
            errors=("target directory must be outside the project root: {0}".format(target),),
        )

    target.mkdir(parents=True, exist_ok=True)
    files_to_copy = [root_path / "ocf.toml"]
    directories_to_copy = [
        root_path / config.paths.creator_profiles,
        root_path / config.paths.workflows,
        root_path / config.paths.skills,
        root_path / config.paths.evals,
    ]
    if include_content:
        directories_to_copy.append(root_path / config.paths.content)

    for file_path in files_to_copy:
        if file_path.exists():
            copy_file_into_root(file_path, root_path, target, created, skipped, errors, force=force)
        else:
            skipped.append(file_path)

    for directory in directories_to_copy:
        if directory.exists():
            copy_tree_contents(directory, target / directory.relative_to(root_path), created, skipped, errors, force=force)
        else:
            skipped.append(directory)

    return CommandReport(
        command="export-pack",
        success=not errors,
        created=tuple(created),
        skipped=tuple(skipped),
        errors=tuple(errors),
        notes=(
            "exported project pack to {0}".format(target),
            "content included: {0}".format("true" if include_content else "false"),
        ),
    )


def run_demo(repo_root, target_dir: str = "", force: bool = False) -> CommandReport:
    """Create a demo project, run the first stage, and return the output paths."""

    root_path = Path(repo_root).resolve()
    target = Path(target_dir).resolve() if target_dir else Path(tempfile.mkdtemp(prefix="ocf_demo_")).resolve()
    example_pack = find_example_pack(root_path)
    demo_notes: list[str] = []
    if example_pack.exists():
        import_report = import_pack(example_pack, target, force=force)
        demo_notes.append("demo source pack: {0}".format(example_pack))
    else:
        import_report = init_project(target, force=force)
        demo_notes.append("example pack not found; generated the default starter project instead")
    if not import_report.success:
        return CommandReport(
            command="run-demo",
            success=False,
            created=import_report.created,
            skipped=import_report.skipped,
            errors=import_report.errors,
            notes=import_report.notes,
        )

    content_dir = target / ProjectConfig.load(target).paths.content
    content_items = sorted(content_dir.glob("*.md"))
    if not content_items:
        return CommandReport(
            command="run-demo",
            success=False,
            created=import_report.created,
            skipped=import_report.skipped,
            errors=("demo project has no content items",),
            notes=import_report.notes,
        )

    outcome = StageExecutor.from_project_root(target).execute_item(content_items[0])
    notes = list(import_report.notes)
    notes.extend(demo_notes)
    notes.extend(
        [
            "demo project: {0}".format(target),
            "demo item: {0}".format(content_items[0]),
            "stage: {0}".format(outcome.stage),
            "success: {0}".format("true" if outcome.success else "false"),
            "next_stage: {0}".format(outcome.next_stage or "none"),
            "run_log: {0}".format(outcome.run_log_path or "none"),
            "open the content item to inspect generated output",
        ]
    )
    return CommandReport(
        command="run-demo",
        success=outcome.success,
        created=import_report.created,
        skipped=import_report.skipped,
        errors=tuple(outcome.blockers),
        notes=tuple(notes),
    )


def copy_tree_contents(
    source: Path,
    target: Path,
    created: list[Path],
    skipped: list[Path],
    errors: list[str],
    force: bool = False,
) -> None:
    for path in sorted(source.rglob("*")):
        if should_ignore_pack_path(path, source):
            continue
        if path.is_dir():
            continue
        destination = target / path.relative_to(source)
        copy_file(path, destination, created, skipped, errors, force=force)


def copy_file_into_root(
    source: Path,
    root: Path,
    target: Path,
    created: list[Path],
    skipped: list[Path],
    errors: list[str],
    force: bool = False,
) -> None:
    copy_file(source, target / source.relative_to(root), created, skipped, errors, force=force)


def copy_file(
    source: Path,
    destination: Path,
    created: list[Path],
    skipped: list[Path],
    errors: list[str],
    force: bool = False,
) -> None:
    if destination.exists() and not force:
        skipped.append(destination)
        return
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        created.append(destination)
    except OSError as exc:
        errors.append("{0}: {1}".format(destination, exc))


def should_ignore_pack_path(path: Path, source_root: Path) -> bool:
    relative_parts = path.relative_to(source_root).parts
    if any(part in PACK_COPY_IGNORE_NAMES for part in relative_parts):
        return True
    return any(part.endswith(".egg-info") for part in relative_parts)


def validate_pack_source(source: Path) -> list[str]:
    """Validate enough pack shape to prevent copying arbitrary directories."""

    errors = []
    if not (source / "ocf.toml").exists():
        errors.append("source pack must contain ocf.toml: {0}".format(source))
    expected_dirs = ("creator_profiles", "workflows", "skill", "evals")
    if not any((source / directory).exists() for directory in expected_dirs):
        errors.append(
            "source pack must contain at least one customizable directory: {0}".format(
                ", ".join(expected_dirs)
            )
        )
    return errors


def find_example_pack(root_path: Path) -> Path:
    """Find the bundled real-problem-solver example from common launch contexts."""

    candidates = [
        root_path / "examples" / "creator_packs" / "real_problem_solver",
        Path(__file__).resolve().parent.parent / "examples" / "creator_packs" / "real_problem_solver",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


def path_is_relative_to(path: Path, possible_parent: Path) -> bool:
    try:
        path.resolve().relative_to(possible_parent.resolve())
        return True
    except ValueError:
        return False


def write_if_allowed(
    path: Path,
    content: str,
    created: list[Path],
    skipped: list[Path],
    errors: list[str],
    force: bool = False,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        skipped.append(path)
        return
    try:
        path.write_text(content, encoding="utf-8")
        created.append(path)
    except OSError as exc:
        errors.append("{0}: {1}".format(path, exc))


def render_config(name: str, workflow: str, profile: str, skill_pack: str) -> str:
    return """[project]
name = {name}
default_workflow = {workflow}
default_creator_profile = {profile}
default_skill_pack = {skill_pack}
default_eval_pack = {workflow}

[paths]
content = "content"
creator_profiles = "creator_profiles"
workflows = "workflows"
skills = "skill"
evals = "evals"
examples = "examples"

[runtime]
runs = "runs"
reviews = "reviews"
locks = "locks"
queue_runs = "queue_runs"
eval_runs = "eval_runs"
memory = "memory"
evidence = "evidence"

[workers]
modules = []
""".format(
        name=toml_string(name),
        workflow=toml_string(workflow),
        profile=toml_string(profile),
        skill_pack=toml_string(skill_pack),
    )


def toml_string(value: str) -> str:
    """Render a safe TOML basic string for scaffolded config values."""

    return json.dumps(str(value))


def render_creator_profile(profile_id: str) -> str:
    return render_markdown_document(
        {"id": profile_id, "title": profile_id.replace("_", " ").title()},
        {
            "Mission": "Define what this creator helps people understand, build, or become.",
            "Audience": "Describe the people this content is for.",
            "Positioning": "Describe what this creator should be known for.",
            "Voice": "Define the voice, language, and energy.",
            "Taste": "Define what great content feels like from this creator.",
            "Proof Standards": "Describe what counts as evidence or proof.",
            "Anti-Patterns": "List the things this content system should avoid.",
            "Topics To Own": "List the problems, markets, or questions this creator wants to own.",
        },
    )


def render_content_item(
    item_id: str,
    title: str,
    workflow: str,
    profile: str,
    raw_idea: str,
    priority: str = "normal",
) -> str:
    return render_markdown_document(
        {
            "id": item_id,
            "title": title,
            "workflow": workflow,
            "creator_profile": profile,
            "current_stage": "ideation",
            "status": "active",
            "human_review_required": False,
            "priority": priority,
        },
        {
            "Raw Idea": raw_idea,
            "Research": "This section is intentionally empty before ideation runs.",
            "Idea Generation": "This section is intentionally empty before ideation runs.",
            "Validation": "This section is intentionally empty before validation runs.",
            "Title Thumbnail Directions": "This section is intentionally empty before packaging runs.",
            "Draft Direction": "This section is intentionally empty before draft direction runs.",
            "Human Draft": "This section is for the creator's human-written draft.",
            "Final Production": "This section is intentionally empty before final production runs.",
            "Run Log": "- item created",
        },
    )


def render_workflow_json(workflow: str, skill_pack: str) -> str:
    payload = {
        "name": workflow,
        "description": "Starter long-form workflow generated by Open Content Framework.",
        "entry_stage": "ideation",
        "skill_pack": skill_pack,
        "eval_pack": workflow,
        "stages": [
            {
                "name": "ideation",
                "label": "Research + Ideation",
                "agent_role": "research_ideation_agent",
                "description": "Turn a raw idea into researched candidate concepts.",
                "reads_sections": ["Raw Idea"],
                "writes_sections": ["Research", "Idea Generation"],
                "required_skills": ["brand_context", "research", "idea_generation"],
                "allowed_capabilities": [
                    "youtube.search_videos",
                    "youtube.get_video",
                    "youtube.get_videos",
                    "youtube.get_comments",
                    "transcript.get_video_transcript",
                    "web_search.search",
                    "web_fetch.fetch_url",
                ],
                "next_stage": "validation",
            },
            {
                "name": "validation",
                "label": "Validation",
                "agent_role": "validation_agent",
                "description": "Decide whether the concept should move forward.",
                "reads_sections": ["Idea Generation"],
                "writes_sections": ["Validation"],
                "required_skills": ["brand_context", "idea_validation"],
                "next_stage": "packaging",
            },
            {
                "name": "packaging",
                "label": "Packaging",
                "agent_role": "packaging_agent",
                "description": "Create title and thumbnail options.",
                "reads_sections": ["Validation"],
                "writes_sections": ["Title Thumbnail Directions"],
                "required_skills": ["brand_context", "packaging"],
                "next_stage": "package_review",
            },
            {
                "name": "package_review",
                "label": "Package Review",
                "agent_role": "human",
                "description": "Human chooses the strongest package.",
                "reads_sections": ["Title Thumbnail Directions"],
                "writes_sections": ["Title Thumbnail Directions"],
                "next_stage": "draft_direction",
                "human_owned": True,
            },
            {
                "name": "draft_direction",
                "label": "Draft Direction",
                "agent_role": "draft_direction_agent",
                "description": "Turn the selected package into a structure and retention plan.",
                "reads_sections": ["Title Thumbnail Directions"],
                "writes_sections": ["Draft Direction"],
                "required_skills": ["brand_context", "draft_direction"],
                "next_stage": "human_writing",
            },
            {
                "name": "human_writing",
                "label": "Human Writing",
                "agent_role": "human",
                "description": "Creator writes the real draft.",
                "reads_sections": ["Draft Direction"],
                "writes_sections": ["Human Draft"],
                "next_stage": "final_production",
                "human_owned": True,
            },
            {
                "name": "final_production",
                "label": "Final Production",
                "agent_role": "final_production_agent",
                "description": "Polish the script and prepare production notes.",
                "reads_sections": ["Human Draft"],
                "writes_sections": ["Final Production"],
                "required_skills": ["brand_context", "final_production"],
                "next_stage": "final_review",
            },
            {
                "name": "final_review",
                "label": "Final Review",
                "agent_role": "human",
                "description": "Human approves the final production handoff.",
                "reads_sections": ["Final Production"],
                "writes_sections": ["Final Production"],
                "next_stage": "complete",
                "human_owned": True,
            },
            {
                "name": "complete",
                "label": "Complete",
                "agent_role": "none",
                "description": "Terminal state.",
                "reads_sections": ["Final Production"],
                "writes_sections": [],
                "terminal": True,
            },
        ],
    }
    return json.dumps(payload, indent=2) + "\n"


def render_skill(skill_name: str) -> str:
    title = skill_name.replace("_", " ").title()
    return render_markdown_document(
        {"id": skill_name, "title": title},
        {
            "Purpose": "Define how the worker should use `{0}` in this workflow.".format(skill_name),
            "When To Use": "Use this skill when the active stage requires `{0}`.".format(skill_name),
            "Inputs": "- content item sections\n- creator profile\n- relevant memory\n- available evidence",
            "Output Contract": "1. Clear decision or artifact\n2. Evidence-aware reasoning\n3. Next-stage handoff",
            "Process": "1. Read the stage goal.\n2. Read the creator profile.\n3. Produce only the sections owned by the stage.",
            "Quality Bar": "- specific\n- useful to the next stage\n- aligned with the creator profile\n- honest about uncertainty",
            "Anti-Patterns": "- generic advice\n- fake certainty\n- rewriting unrelated sections",
        },
    )


def render_eval_json(stage_name: str) -> str:
    payload = {
        "stage": stage_name,
        "description": "Starter eval for {0}.".format(stage_name),
        "rubric_threshold": 65,
        "allow_warn_below_threshold": True,
        "lightweight": stage_name in {"package_review", "human_writing", "final_review"},
        "dimensions": [
            {
                "name": "clarity",
                "label": "Clarity",
                "weight": 25,
                "keywords": ["clear", "specific", "decision"],
            },
            {
                "name": "creator_fit",
                "label": "Creator Fit",
                "weight": 25,
                "keywords": ["creator", "audience", "voice"],
            },
            {
                "name": "proof_strength",
                "label": "Proof Strength",
                "weight": 25,
                "keywords": ["proof", "evidence", "reason"],
            },
            {
                "name": "handoff_quality",
                "label": "Handoff Quality",
                "weight": 25,
                "keywords": ["next", "handoff", "action"],
            },
        ],
    }
    return json.dumps(payload, indent=2) + "\n"


def normalize_file_id(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower()).strip("_")
    return slug or "untitled_item"
