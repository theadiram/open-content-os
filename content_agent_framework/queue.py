"""Sequential queue runner for processing multiple content items."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional, Sequence

from .contracts import bool_from_metadata
from .execution import StageExecutor
from .frontmatter import render_markdown_document
from .project import FrameworkProject, load_content_item


SKIP_STATUSES = {"awaiting_human", "blocked", "cancelled"}
PRIORITY_SCORES = {
    "critical": 4,
    "urgent": 4,
    "high": 3,
    "medium": 2,
    "normal": 1,
    "default": 1,
    "low": 0,
}


@dataclass(frozen=True)
class QueueItemReport:
    """One item's result inside a queue run."""

    item_id: str
    title: str
    path: Path
    initial_stage: str
    final_stage: str
    final_status: str
    executed_stages: Sequence[str] = field(default_factory=tuple)
    skipped: bool = False
    skip_reason: str = ""
    notes: Sequence[str] = field(default_factory=tuple)

    def render_line(self) -> str:
        if self.skipped:
            return "- `{0}` skipped: {1}".format(self.path.name, self.skip_reason)

        stages = " -> ".join(self.executed_stages) if self.executed_stages else "_none_"
        return (
            "- `{0}` ran stages `{1}` and ended at `{2}` with status `{3}`".format(
                self.path.name,
                stages,
                self.final_stage,
                self.final_status,
            )
        )


@dataclass(frozen=True)
class QueueRunReport:
    """Batch-level result for one queue pass."""

    scanned_count: int
    runnable_count: int
    processed_count: int
    skipped_count: int
    blocked_count: int
    awaiting_human_count: int
    ready_count: int
    item_reports: Sequence[QueueItemReport] = field(default_factory=tuple)
    queue_log_path: Optional[Path] = None

    def render_lines(self) -> Sequence[str]:
        lines = [
            "scanned_count: {0}".format(self.scanned_count),
            "runnable_count: {0}".format(self.runnable_count),
            "processed_count: {0}".format(self.processed_count),
            "skipped_count: {0}".format(self.skipped_count),
            "blocked_count: {0}".format(self.blocked_count),
            "awaiting_human_count: {0}".format(self.awaiting_human_count),
            "ready_count: {0}".format(self.ready_count),
        ]
        if self.queue_log_path:
            lines.append("queue_log: {0}".format(self.queue_log_path))
        if self.item_reports:
            lines.append("items:")
            lines.extend(report.render_line() for report in self.item_reports)
        return lines


@dataclass
class QueueRunner:
    """Run eligible content items sequentially through automated stages."""

    project: FrameworkProject
    executor: StageExecutor
    max_stage_hops_per_item: int = 25

    @classmethod
    def from_project_root(cls, root) -> "QueueRunner":
        project = FrameworkProject.load(root)
        executor = StageExecutor.from_project_root(root)
        return cls(project=project, executor=executor)

    def run(self, limit: Optional[int] = None) -> QueueRunReport:
        content_items = list(self.project.list_content_items())
        scanned_count = len(content_items)

        skipped_reports = []
        runnable_items = []

        for item in content_items:
            skip_reason = self._skip_reason_for_item(item)
            if skip_reason:
                skipped_reports.append(
                    QueueItemReport(
                        item_id=item.identifier,
                        title=item.title,
                        path=item.path,
                        initial_stage=item.current_stage,
                        final_stage=item.current_stage,
                        final_status=item.status,
                        skipped=True,
                        skip_reason=skip_reason,
                    )
                )
                continue
            runnable_items.append(item)

        runnable_items = sorted(runnable_items, key=self._priority_key)
        runnable_count = len(runnable_items)
        if limit is not None:
            runnable_items = runnable_items[: max(limit, 0)]

        processed_reports = [self._process_item(item.path) for item in runnable_items]
        item_reports = tuple(processed_reports + skipped_reports)

        report = QueueRunReport(
            scanned_count=scanned_count,
            runnable_count=runnable_count,
            processed_count=len(processed_reports),
            skipped_count=len(skipped_reports),
            blocked_count=sum(1 for report in processed_reports if report.final_status == "blocked"),
            awaiting_human_count=sum(1 for report in processed_reports if report.final_status == "awaiting_human"),
            ready_count=sum(1 for report in processed_reports if report.final_status == "ready"),
            item_reports=item_reports,
        )
        return self._write_queue_log(report)

    def _process_item(self, item_path: Path) -> QueueItemReport:
        initial_item = load_content_item(item_path)
        initial_stage = initial_item.current_stage
        executed_stages = []
        notes = []

        for _ in range(self.max_stage_hops_per_item):
            item = load_content_item(item_path)
            workflow = self.project.require_workflow(item.workflow)
            stage = workflow.require_stage(item.current_stage)

            stop_reason = self._stop_reason_for_runtime_state(item, stage.terminal, stage.human_owned)
            if stop_reason:
                notes.append(stop_reason)
                return QueueItemReport(
                    item_id=item.identifier,
                    title=item.title,
                    path=item.path,
                    initial_stage=initial_stage,
                    final_stage=item.current_stage,
                    final_status=item.status,
                    executed_stages=tuple(executed_stages),
                    notes=tuple(notes),
                )

            previous_stage = item.current_stage
            outcome = self.executor.execute_item(item_path)
            executed_stages.append(outcome.stage)

            updated_item = load_content_item(item_path)
            updated_workflow = self.project.require_workflow(updated_item.workflow)
            updated_stage = updated_workflow.require_stage(updated_item.current_stage)

            if not outcome.success:
                notes.append("stage blocked after execution")
                return QueueItemReport(
                    item_id=updated_item.identifier,
                    title=updated_item.title,
                    path=updated_item.path,
                    initial_stage=initial_stage,
                    final_stage=updated_item.current_stage,
                    final_status=updated_item.status,
                    executed_stages=tuple(executed_stages),
                    notes=tuple(notes),
                )

            if updated_item.current_stage == previous_stage and not updated_stage.terminal and not updated_stage.human_owned:
                notes.append("queue safety stop: stage did not advance after a successful run")
                return QueueItemReport(
                    item_id=updated_item.identifier,
                    title=updated_item.title,
                    path=updated_item.path,
                    initial_stage=initial_stage,
                    final_stage=updated_item.current_stage,
                    final_status="blocked",
                    executed_stages=tuple(executed_stages),
                    notes=tuple(notes),
                )

            stop_reason = self._stop_reason_for_runtime_state(
                updated_item,
                updated_stage.terminal,
                updated_stage.human_owned,
            )
            if stop_reason:
                notes.append(stop_reason)
                return QueueItemReport(
                    item_id=updated_item.identifier,
                    title=updated_item.title,
                    path=updated_item.path,
                    initial_stage=initial_stage,
                    final_stage=updated_item.current_stage,
                    final_status=updated_item.status,
                    executed_stages=tuple(executed_stages),
                    notes=tuple(notes),
                )

        final_item = load_content_item(item_path)
        notes.append("queue safety stop: maximum stage hops reached")
        return QueueItemReport(
            item_id=final_item.identifier,
            title=final_item.title,
            path=final_item.path,
            initial_stage=initial_stage,
            final_stage=final_item.current_stage,
            final_status="blocked",
            executed_stages=tuple(executed_stages),
            notes=tuple(notes),
        )

    def _skip_reason_for_item(self, item) -> str:
        try:
            workflow = self.project.require_workflow(item.workflow)
            self.project.require_creator_profile(item.creator_profile)
            stage = workflow.require_stage(item.current_stage)
        except KeyError as error:
            return "invalid framework reference: {0}".format(error)

        if item.status in SKIP_STATUSES:
            return "status `{0}` is not queue-runnable".format(item.status)
        if bool_from_metadata(item.metadata, "human_review_required", False):
            return "item is waiting for human review"
        if stage.terminal:
            return "item is already at a terminal stage"
        if stage.human_owned:
            return "current stage is human-owned"
        return ""

    def _stop_reason_for_runtime_state(self, item, is_terminal: bool, is_human_owned: bool) -> str:
        if item.status in SKIP_STATUSES:
            return "queue stopped because status became `{0}`".format(item.status)
        if bool_from_metadata(item.metadata, "human_review_required", False):
            return "queue stopped because human review is required"
        if is_terminal:
            return "queue stopped because the item reached a terminal stage"
        if is_human_owned:
            return "queue stopped because the next stage is human-owned"
        return ""

    def _priority_key(self, item) -> tuple[int, datetime, str]:
        return (
            -self._priority_score(item.metadata.get("priority")),
            self._last_run_at(item.metadata.get("last_run_at")),
            str(item.path),
        )

    def _priority_score(self, raw_priority) -> int:
        if raw_priority is None:
            return PRIORITY_SCORES["default"]
        if isinstance(raw_priority, (int, float)):
            return int(raw_priority)
        normalized = str(raw_priority).strip().lower()
        return PRIORITY_SCORES.get(normalized, PRIORITY_SCORES["default"])

    def _last_run_at(self, raw_value) -> datetime:
        if not raw_value:
            return datetime.min
        if isinstance(raw_value, datetime):
            return raw_value
        try:
            return datetime.strptime(str(raw_value), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return datetime.min

    def _write_queue_log(self, report: QueueRunReport) -> QueueRunReport:
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        queue_dir = self.project.root / "queue_runs"
        queue_dir.mkdir(parents=True, exist_ok=True)
        path = queue_dir / "{0}-queue-run.md".format(timestamp)

        metadata = {
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "scanned_count": report.scanned_count,
            "runnable_count": report.runnable_count,
            "processed_count": report.processed_count,
            "skipped_count": report.skipped_count,
            "blocked_count": report.blocked_count,
            "awaiting_human_count": report.awaiting_human_count,
            "ready_count": report.ready_count,
        }
        sections = {
            "Processed Items": self._render_item_lines(item for item in report.item_reports if not item.skipped),
            "Skipped Items": self._render_item_lines(item for item in report.item_reports if item.skipped),
        }
        path.write_text(render_markdown_document(metadata, sections), encoding="utf-8")
        return QueueRunReport(
            scanned_count=report.scanned_count,
            runnable_count=report.runnable_count,
            processed_count=report.processed_count,
            skipped_count=report.skipped_count,
            blocked_count=report.blocked_count,
            awaiting_human_count=report.awaiting_human_count,
            ready_count=report.ready_count,
            item_reports=report.item_reports,
            queue_log_path=path,
        )

    def _render_item_lines(self, reports: Iterable[QueueItemReport]) -> str:
        rendered = [report.render_line() for report in reports]
        if not rendered:
            return "_None._"
        return "\n".join(rendered)
