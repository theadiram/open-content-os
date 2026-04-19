"""Write execution artifacts back into content items and run logs."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Dict

from .contracts import ContentItem, ExecutionOutcome, WorkflowDefinition
from .frontmatter import render_markdown_document
from .locks import find_locked_write_conflicts
from .project import load_content_item


def persist_execution_outcome(
    project_root: Path,
    item_path: Path,
    workflow: WorkflowDefinition,
    outcome: ExecutionOutcome,
    update_item: bool = True,
) -> ExecutionOutcome:
    """Write the detailed run log plus a summary back into the content item."""

    run_log_path = write_run_log(project_root, outcome)
    updated_outcome = ExecutionOutcome(
        item_id=outcome.item_id,
        title=outcome.title,
        workflow=outcome.workflow,
        stage=outcome.stage,
        agent_role=outcome.agent_role,
        success=outcome.success,
        attempts_used=outcome.attempts_used,
        next_stage=outcome.next_stage,
        status=outcome.status,
        human_review_required=outcome.human_review_required,
        write_sections=outcome.write_sections,
        summary=outcome.summary,
        confidence=outcome.confidence,
        assumptions=outcome.assumptions,
        risks=outcome.risks,
        recommended_next_action=outcome.recommended_next_action,
        warnings=outcome.warnings,
        blockers=outcome.blockers,
        notes=outcome.notes,
        run_log_path=run_log_path,
        eval_verdict=outcome.eval_verdict,
        eval_score=outcome.eval_score,
        eval_log_path=outcome.eval_log_path,
    )
    if update_item:
        update_content_item(project_root, item_path, workflow, updated_outcome)
    return updated_outcome


def write_run_log(project_root: Path, outcome: ExecutionOutcome) -> Path:
    """Write one detailed stage run record into `runs/`."""

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = project_root / "runs" / outcome.item_id
    run_dir.mkdir(parents=True, exist_ok=True)
    slug = "{0}-{1}-{2}.md".format(timestamp, outcome.stage, "success" if outcome.success else "blocked")
    path = run_dir / slug

    metadata = {
        "item_id": outcome.item_id,
        "title": outcome.title,
        "workflow": outcome.workflow,
        "stage": outcome.stage,
        "agent_role": outcome.agent_role,
        "success": outcome.success,
        "attempts_used": outcome.attempts_used,
        "status": outcome.status,
        "human_review_required": outcome.human_review_required,
        "next_stage": outcome.next_stage or "",
    }
    sections: Dict[str, str] = {
        "Summary": outcome.summary or "_No summary provided._",
        "Notes": render_bullets(outcome.notes),
        "Warnings": render_bullets(outcome.warnings),
        "Assumptions": render_bullets(outcome.assumptions),
        "Risks": render_bullets(outcome.risks),
        "Blockers": render_bullets(outcome.blockers),
        "Recommended Next Action": outcome.recommended_next_action or "_None._",
    }
    for section_name, content in outcome.write_sections.items():
        sections["Artifact - {0}".format(section_name)] = content
    path.write_text(render_markdown_document(metadata, sections), encoding="utf-8")
    return path


def update_content_item(project_root: Path, item_path: Path, workflow: WorkflowDefinition, outcome: ExecutionOutcome) -> None:
    """Apply the accepted outcome to the canonical content item file."""

    item = load_content_item(item_path)
    lock_conflicts = find_locked_write_conflicts(item.metadata, tuple(outcome.write_sections.keys()))
    if lock_conflicts:
        raise ValueError("cannot write locked sections: {0}".format(", ".join(lock_conflicts)))
    metadata = dict(item.metadata)
    sections = dict(item.sections)

    for section_name, content in outcome.write_sections.items():
        sections[section_name] = content

    metadata["current_stage"] = outcome.next_stage or outcome.stage
    metadata["status"] = outcome.status
    metadata["human_review_required"] = outcome.human_review_required
    metadata["last_run_stage"] = outcome.stage
    metadata["last_run_status"] = outcome.status
    metadata["last_run_success"] = outcome.success
    metadata["last_run_attempts"] = outcome.attempts_used
    metadata["last_run_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if outcome.eval_verdict:
        metadata["last_eval_verdict"] = outcome.eval_verdict
    if outcome.eval_score is not None:
        metadata["last_eval_score"] = outcome.eval_score
    if outcome.eval_log_path:
        metadata["last_eval_log"] = relative_to_project(outcome.eval_log_path, project_root)

    if outcome.run_log_path:
        metadata["last_run_log"] = relative_to_project(outcome.run_log_path, project_root)

    next_stage = workflow.stages.get(outcome.next_stage) if outcome.next_stage else None
    if next_stage and next_stage.human_owned:
        metadata["human_review_required"] = True
        metadata["status"] = "awaiting_human"

    run_log_summary = sections.get("Run Log", "").strip()
    new_line = "- {0}: stage `{1}` {2} after {3} attempt(s). next stage: `{4}`. run log: `{5}`".format(
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        outcome.stage,
        "succeeded" if outcome.success else "blocked",
        outcome.attempts_used,
        outcome.next_stage or outcome.stage,
        outcome.run_log_path.name if outcome.run_log_path else "not-written",
    )
    sections["Run Log"] = "{0}\n{1}".format(run_log_summary, new_line).strip()

    item_path.write_text(render_markdown_document(metadata, sections), encoding="utf-8")


def render_bullets(values) -> str:
    """Render a list-like value as markdown bullets."""

    if not values:
        return "_None._"
    return "\n".join("- {0}".format(value) for value in values)


def relative_to_project(path: Path, project_root: Path) -> str:
    """Render artifact links relative to the project when possible."""

    resolved_path = path.resolve()
    resolved_root = project_root.resolve()
    try:
        return str(resolved_path.relative_to(resolved_root))
    except ValueError:
        return str(resolved_path)
