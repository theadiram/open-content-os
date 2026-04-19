"""Human review actions and state transition control."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional, Sequence

from .evaluation import EvaluationEngine
from .execution import StageExecutor
from .frontmatter import render_markdown_document
from .locks import LockController
from .memory import MemoryController
from .project import FrameworkProject, load_content_item


@dataclass(frozen=True)
class ReviewOutcome:
    """Result of one human review action."""

    item_id: str
    title: str
    action: str
    stage: str
    success: bool
    status: str
    current_stage: str
    next_stage: Optional[str]
    note: str = ""
    review_log_path: Optional[Path] = None
    notes: Sequence[str] = ()

    def render_lines(self) -> Sequence[str]:
        lines = [
            "item_id: {0}".format(self.item_id),
            "title: {0}".format(self.title),
            "action: {0}".format(self.action),
            "stage: {0}".format(self.stage),
            "success: {0}".format("true" if self.success else "false"),
            "status: {0}".format(self.status),
            "current_stage: {0}".format(self.current_stage),
        ]
        if self.next_stage:
            lines.append("next_stage: {0}".format(self.next_stage))
        if self.note:
            lines.append("note: {0}".format(self.note))
        if self.review_log_path:
            lines.append("review_log: {0}".format(self.review_log_path))
        if self.notes:
            lines.append("notes:")
            lines.extend("- {0}".format(note) for note in self.notes)
        return lines


@dataclass
class ReviewController:
    """Apply human review actions to content items."""

    project: FrameworkProject
    executor: StageExecutor
    evaluator: EvaluationEngine
    memory_controller: MemoryController

    @classmethod
    def from_project_root(cls, root) -> "ReviewController":
        project = FrameworkProject.load(root)
        executor = StageExecutor.from_project_root(root)
        evaluator = EvaluationEngine.from_project_root(root)
        memory_controller = MemoryController.from_project_root(root)
        return cls(project=project, executor=executor, evaluator=evaluator, memory_controller=memory_controller)

    def approve(self, item_path, note: str = "", payload: Optional[dict] = None) -> ReviewOutcome:
        item_path = self._resolve_item_path(item_path)
        item = load_content_item(item_path)
        workflow = self.project.require_workflow(item.workflow)
        stage = workflow.require_stage(item.current_stage)

        review_log_path = self._write_review_file(
            item=item,
            stage_name=stage.name,
            action="approve",
            note=note,
            payload=payload,
            archive_sections=(),
        )

        next_stage = stage.next_stage or stage.name
        next_stage_spec = workflow.require_stage(next_stage)
        status = "approved" if next_stage_spec.terminal else (
            "awaiting_human" if next_stage_spec.human_owned else "active"
        )
        self._update_item_state(
            item_path=item_path,
            action="approve",
            from_stage=stage.name,
            to_stage=next_stage,
            status=status,
            human_review_required=bool(next_stage_spec.human_owned),
            note=note,
            review_log_path=review_log_path,
            add_approved_stage=stage.name,
            payload=payload,
        )
        self._apply_lock_policy(
            item_path=item_path,
            action="approve",
            stage_name=stage.name,
            source_action="review_approve",
            note=note,
            payload=payload,
        )
        eval_report = self.evaluator.evaluate_item_stage(item_path, stage_name=stage.name, source="human_review")

        outcome = ReviewOutcome(
            item_id=item.identifier,
            title=item.title,
            action="approve",
            stage=stage.name,
            success=True,
            status=status,
            current_stage=next_stage,
            next_stage=next_stage,
            note=note,
            review_log_path=review_log_path,
            notes=("eval verdict: {0} ({1})".format(eval_report.verdict, eval_report.total_score),),
        )
        self.memory_controller.record_review_outcome(item_path, outcome)
        return outcome

    def revise(self, item_path, note: str, payload: Optional[dict] = None) -> ReviewOutcome:
        if not note.strip():
            raise ValueError("revise requires a note")

        item_path = self._resolve_item_path(item_path)
        item = load_content_item(item_path)
        workflow = self.project.require_workflow(item.workflow)
        stage = workflow.require_stage(item.current_stage)
        target_stage = self._revision_target_stage(workflow, stage.name)
        archive_sections = self._sections_to_archive(workflow, target_stage)

        review_log_path = self._write_review_file(
            item=item,
            stage_name=stage.name,
            action="revise",
            note=note,
            payload=payload,
            archive_sections=archive_sections,
        )
        self._update_item_state(
            item_path=item_path,
            action="revise",
            from_stage=stage.name,
            to_stage=target_stage,
            status="needs_revision",
            human_review_required=False,
            note=note,
            review_log_path=review_log_path,
            increment_revision_for=target_stage,
            payload=payload,
        )
        self._apply_lock_policy(
            item_path=item_path,
            action="revise",
            stage_name=stage.name,
            source_action="review_revise",
            note=note,
            payload=payload,
        )

        execution_outcome = self.executor.execute_item(item_path)
        outcome = ReviewOutcome(
            item_id=item.identifier,
            title=item.title,
            action="revise",
            stage=stage.name,
            success=execution_outcome.success,
            status=execution_outcome.status,
            current_stage=execution_outcome.next_stage or target_stage,
            next_stage=execution_outcome.next_stage,
            note=note,
            review_log_path=review_log_path,
            notes=("target rerun stage: {0}".format(target_stage),),
        )
        self.memory_controller.record_review_outcome(item_path, outcome)
        return outcome

    def reject(self, item_path, note: str, payload: Optional[dict] = None) -> ReviewOutcome:
        if not note.strip():
            raise ValueError("reject requires a note")

        item_path = self._resolve_item_path(item_path)
        item = load_content_item(item_path)
        workflow = self.project.require_workflow(item.workflow)
        stage = workflow.require_stage(item.current_stage)
        target_stage = self._revision_target_stage(workflow, stage.name)
        archive_sections = self._sections_to_archive(workflow, target_stage)

        review_log_path = self._write_review_file(
            item=item,
            stage_name=stage.name,
            action="reject",
            note=note,
            payload=payload,
            archive_sections=archive_sections,
        )
        self._update_item_state(
            item_path=item_path,
            action="reject",
            from_stage=stage.name,
            to_stage=target_stage,
            status="blocked",
            human_review_required=False,
            note=note,
            review_log_path=review_log_path,
            add_rejected_stage=target_stage,
            payload=payload,
        )
        self._apply_lock_policy(
            item_path=item_path,
            action="reject",
            stage_name=stage.name,
            source_action="review_reject",
            note=note,
            payload=payload,
        )

        outcome = ReviewOutcome(
            item_id=item.identifier,
            title=item.title,
            action="reject",
            stage=stage.name,
            success=True,
            status="blocked",
            current_stage=target_stage,
            next_stage=target_stage,
            note=note,
            review_log_path=review_log_path,
            notes=("explicit rerun required before this stage executes again",),
        )
        self.memory_controller.record_review_outcome(item_path, outcome)
        return outcome

    def complete_human_stage(self, item_path, note: str = "", payload: Optional[dict] = None) -> ReviewOutcome:
        item_path = self._resolve_item_path(item_path)
        item = load_content_item(item_path)
        workflow = self.project.require_workflow(item.workflow)
        stage = workflow.require_stage(item.current_stage)
        if not stage.human_owned:
            raise ValueError("complete-human-stage can only be used on a human-owned stage")

        if stage.name == "human_writing" and not item.sections.get("Human Draft", "").strip():
            raise ValueError("Human Draft must be non-empty before completing human_writing")

        review_log_path = self._write_review_file(
            item=item,
            stage_name=stage.name,
            action="complete_human_stage",
            note=note,
            payload=payload,
            archive_sections=(),
        )

        next_stage = stage.next_stage or stage.name
        next_stage_spec = workflow.require_stage(next_stage)
        status = "approved" if next_stage_spec.terminal else (
            "awaiting_human" if next_stage_spec.human_owned else "active"
        )
        self._update_item_state(
            item_path=item_path,
            action="complete_human_stage",
            from_stage=stage.name,
            to_stage=next_stage,
            status=status,
            human_review_required=bool(next_stage_spec.human_owned),
            note=note,
            review_log_path=review_log_path,
            add_approved_stage=stage.name,
            payload=payload,
        )
        self._apply_lock_policy(
            item_path=item_path,
            action="complete_human_stage",
            stage_name=stage.name,
            source_action="complete_human_stage",
            note=note,
            payload=payload,
        )
        eval_report = self.evaluator.evaluate_item_stage(item_path, stage_name=stage.name, source="human_review")

        outcome = ReviewOutcome(
            item_id=item.identifier,
            title=item.title,
            action="complete_human_stage",
            stage=stage.name,
            success=True,
            status=status,
            current_stage=next_stage,
            next_stage=next_stage,
            note=note,
            review_log_path=review_log_path,
            notes=("eval verdict: {0} ({1})".format(eval_report.verdict, eval_report.total_score),),
        )
        self.memory_controller.record_review_outcome(item_path, outcome)
        return outcome

    def skip_to_stage(self, item_path, target_stage: str, note: str = "", payload: Optional[dict] = None) -> ReviewOutcome:
        item_path = self._resolve_item_path(item_path)
        item = load_content_item(item_path)
        workflow = self.project.require_workflow(item.workflow)
        normalized_target = target_stage.strip().lower().replace("-", "_").replace(" ", "_")
        target_spec = workflow.require_stage(normalized_target)

        review_log_path = self._write_review_file(
            item=item,
            stage_name=item.current_stage,
            action="skip_to_stage",
            note=note,
            payload={**(payload or {}), "target_stage": normalized_target},
            archive_sections=(),
        )

        status = "approved" if target_spec.terminal else (
            "awaiting_human" if target_spec.human_owned else "active"
        )
        self._update_item_state(
            item_path=item_path,
            action="skip_to_stage",
            from_stage=item.current_stage,
            to_stage=normalized_target,
            status=status,
            human_review_required=bool(target_spec.human_owned),
            note=note,
            review_log_path=review_log_path,
            payload={**(payload or {}), "target_stage": normalized_target},
        )

        outcome = ReviewOutcome(
            item_id=item.identifier,
            title=item.title,
            action="skip_to_stage",
            stage=item.current_stage,
            success=True,
            status=status,
            current_stage=normalized_target,
            next_stage=normalized_target,
            note=note,
            review_log_path=review_log_path,
        )
        self.memory_controller.record_review_outcome(item_path, outcome)
        return outcome

    def _resolve_item_path(self, item_path) -> Path:
        path = Path(item_path)
        if path.is_absolute():
            return path
        return (self.project.root / path).resolve()

    def _apply_lock_policy(
        self,
        item_path: Path,
        action: str,
        stage_name: str,
        source_action: str,
        note: str,
        payload: Optional[dict],
    ) -> None:
        controller = LockController(project=self.project)
        sections = self._sections_for_lock_policy(stage_name, action)
        if not sections:
            return
        if action == "approve":
            controller.lock_sections(item_path, sections, source_action=source_action, note=note)
        elif action in {"revise", "reject"}:
            controller.unlock_sections(item_path, sections, source_action=source_action, note=note)
        elif action == "complete_human_stage":
            controller.lock_sections(item_path, sections, source_action=source_action, note=note)

    def _sections_for_lock_policy(self, stage_name: str, action: str) -> Sequence[str]:
        if stage_name == "package_review":
            return ("Title Thumbnail Directions", "Packaging Selection")
        if stage_name == "human_writing":
            if action == "complete_human_stage":
                return ("Human Draft",)
            return ()
        if stage_name == "final_review":
            if action == "approve":
                return ("Human Draft", "Final Production")
            if action in {"revise", "reject"}:
                return ("Final Production",)
        return ()

    def _revision_target_stage(self, workflow, stage_name: str) -> str:
        stage = workflow.require_stage(stage_name)
        if not stage.human_owned:
            return stage.name

        previous = self._previous_stage_name(workflow, stage.name)
        if previous is None:
            return stage.name
        return previous

    def _previous_stage_name(self, workflow, stage_name: str) -> Optional[str]:
        ordered_names = list(workflow.stages.keys())
        if stage_name not in ordered_names:
            return None
        index = ordered_names.index(stage_name)
        if index == 0:
            return None
        return ordered_names[index - 1]

    def _sections_to_archive(self, workflow, target_stage: str) -> Sequence[str]:
        return workflow.require_stage(target_stage).writes_sections

    def _write_review_file(
        self,
        item,
        stage_name: str,
        action: str,
        note: str,
        payload: Optional[dict],
        archive_sections: Sequence[str],
    ) -> Path:
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        review_dir = self.project.root / "reviews" / item.identifier / stage_name
        review_dir.mkdir(parents=True, exist_ok=True)
        path = review_dir / "{0}-{1}.md".format(timestamp, action)

        metadata = {
            "item_id": item.identifier,
            "title": item.title,
            "stage": stage_name,
            "action": action,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        sections = {
            "Review Note": note or "_No note provided._",
            "Payload": render_mapping(payload or {}),
            "Archived Artifact": render_archived_sections(item, archive_sections),
        }
        path.write_text(render_markdown_document(metadata, sections), encoding="utf-8")
        return path

    def _update_item_state(
        self,
        item_path: Path,
        action: str,
        from_stage: str,
        to_stage: str,
        status: str,
        human_review_required: bool,
        note: str,
        review_log_path: Path,
        payload: Optional[dict] = None,
        add_approved_stage: Optional[str] = None,
        add_rejected_stage: Optional[str] = None,
        increment_revision_for: Optional[str] = None,
    ) -> None:
        item = load_content_item(item_path)
        metadata = dict(item.metadata)
        sections = dict(item.sections)

        metadata["current_stage"] = to_stage
        metadata["status"] = status
        metadata["human_review_required"] = human_review_required
        metadata["last_review_action"] = action
        metadata["last_review_stage"] = from_stage
        metadata["last_review_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        metadata["last_review_log"] = str(review_log_path.resolve().relative_to(item_path.parent.parent.resolve()))

        approved_stages = listify(metadata.get("approved_stages", []))
        rejected_stages = listify(metadata.get("rejected_stages", []))
        revision_counts = parse_revision_counts(listify(metadata.get("revision_counts", [])))

        if add_approved_stage and add_approved_stage not in approved_stages:
            approved_stages.append(add_approved_stage)
        if add_rejected_stage and add_rejected_stage not in rejected_stages:
            rejected_stages.append(add_rejected_stage)
        if increment_revision_for:
            revision_counts[increment_revision_for] = revision_counts.get(increment_revision_for, 0) + 1

        metadata["approved_stages"] = approved_stages
        metadata["rejected_stages"] = rejected_stages
        metadata["revision_counts"] = [
            "{0}={1}".format(stage_name, count) for stage_name, count in sorted(revision_counts.items())
        ]

        review_summary = sections.get("Review Summary", "").strip()
        summary_line = "- {0}: `{1}` on stage `{2}` -> `{3}`. note: {4}".format(
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            action,
            from_stage,
            to_stage,
            note or "none",
        )
        sections["Review Summary"] = "{0}\n{1}".format(review_summary, summary_line).strip()

        if payload and "top_choices" in payload and "primary_choice" in payload:
            sections["Packaging Selection"] = render_packaging_selection(payload)

        item_path.write_text(render_markdown_document(metadata, sections), encoding="utf-8")


def listify(raw) -> list[str]:
    if isinstance(raw, str):
        return [raw] if raw else []
    return [str(value) for value in raw]


def parse_revision_counts(values: Iterable[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        if "=" not in value:
            continue
        stage, raw_count = value.split("=", 1)
        try:
            counts[stage] = int(raw_count)
        except ValueError:
            continue
    return counts


def render_mapping(payload: dict) -> str:
    if not payload:
        return "_None._"
    return "\n".join("- {0}: {1}".format(key, value) for key, value in payload.items())


def render_archived_sections(item, section_names: Sequence[str]) -> str:
    if not section_names:
        return "_No artifact archived for this action._"
    parts = []
    for section_name in section_names:
        parts.append("## {0}".format(section_name))
        parts.append("")
        parts.append(item.sections.get(section_name, "_Section missing._"))
        parts.append("")
    return "\n".join(parts).strip()


def render_packaging_selection(payload: dict) -> str:
    top_choices = payload.get("top_choices", [])
    primary_choice = payload.get("primary_choice", "")
    lines = [
        "Primary pair: {0}".format(primary_choice or "_none_"),
        "",
        "Top three pairs:",
    ]
    for value in top_choices:
        lines.append("- {0}".format(value))
    return "\n".join(lines).strip()
