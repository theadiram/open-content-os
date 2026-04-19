"""Coordinator/orchestrator for the generic framework scaffold."""

from dataclasses import dataclass
from pathlib import Path

from .contracts import ExecutionPlan, bool_from_metadata
from .locks import find_locked_write_conflicts
from .project import FrameworkProject, load_content_item
from .tooling import resolve_stage_capabilities


@dataclass
class WorkflowOrchestrator:
    """Build dry-run plans for content items."""

    project: FrameworkProject

    @classmethod
    def from_project_root(cls, root) -> "WorkflowOrchestrator":
        return cls(project=FrameworkProject.load(root))

    def plan_for_item(self, item_path) -> ExecutionPlan:
        item = load_content_item(self._resolve_item_path(item_path))
        workflow = self.project.require_workflow(item.workflow)
        creator_profile = self.project.require_creator_profile(item.creator_profile)
        skill_pack = self.project.require_skill_pack(workflow.skill_pack)
        stage = workflow.require_stage(item.current_stage or workflow.entry_stage)

        blockers = []
        notes = [
            "creator_profile: {0}".format(creator_profile.identifier),
            "skill_pack: {0}".format(skill_pack.name),
            "workflow_file: {0}".format(workflow.path),
        ]

        missing_sections = item.missing_sections(stage.reads_sections)
        if missing_sections:
            blockers.append(
                "missing required sections for stage '{0}': {1}".format(
                    stage.name, ", ".join(missing_sections)
                )
            )

        if bool_from_metadata(item.metadata, "human_review_required", False):
            blockers.append("human review is still required before another automated stage can run")

        if stage.human_owned:
            blockers.append("stage '{0}' is human-owned and should not be run by an automated worker".format(stage.name))

        missing_skills = [skill_id for skill_id in stage.required_skills if skill_id not in skill_pack.templates]
        if missing_skills:
            blockers.append(
                "missing required skill templates in pack '{0}': {1}".format(
                    skill_pack.name, ", ".join(missing_skills)
                )
            )

        locked_conflicts = find_locked_write_conflicts(item.metadata, stage.writes_sections)
        if locked_conflicts:
            notes.append(
                "warning: stage writes currently target locked sections: {0}".format(
                    ", ".join(locked_conflicts)
                )
            )

        if stage.terminal:
            notes.append("terminal stage reached")

        allowed_capabilities = tuple(resolve_stage_capabilities(stage))
        if allowed_capabilities:
            notes.append("external capabilities available to this stage: {0}".format(", ".join(allowed_capabilities)))

        return ExecutionPlan(
            item_id=item.identifier,
            title=item.title,
            workflow=workflow.name,
            stage=stage.name,
            agent_role=stage.agent_role,
            human_owned=stage.human_owned,
            reads_sections=tuple(stage.reads_sections),
            writes_sections=tuple(stage.writes_sections),
            required_skills=tuple(stage.required_skills),
            allowed_capabilities=allowed_capabilities,
            next_stage=stage.next_stage,
            blockers=tuple(blockers),
            notes=tuple(notes),
        )

    def _resolve_item_path(self, item_path) -> Path:
        path = Path(item_path)
        if path.is_absolute():
            return path
        return (self.project.root / path).resolve()
