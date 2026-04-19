"""Memory runtime for candidate extraction, promotion, and retrieval."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional, Sequence

from .contracts import ExecutionOutcome, StageEvalReport, normalize_key
from .frontmatter import parse_markdown_document, parse_sections, render_markdown_document
from .project import FrameworkProject, load_content_item


MEMORY_TYPES = (
    "creator_memory",
    "workflow_memory",
    "content_item_memory",
    "pattern_memory",
)
MEMORY_STATUSES = (
    "candidate",
    "promoted",
    "rejected",
    "archived",
)
AUTO_PROMOTE_TYPES = {"workflow_memory", "pattern_memory"}
MAX_RETRIEVED_MEMORIES = 5


@dataclass(frozen=True)
class MemoryEntry:
    """One memory entry stored on disk."""

    identifier: str
    memory_type: str
    status: str
    scope_key: str
    stage_name: str
    polarity: str
    source_kind: str
    source_ref: str
    fingerprint: str
    occurrence_count: int
    created_at: str
    last_observed_at: str
    workflow: str = ""
    creator_profile: str = ""
    lesson: str = ""
    evidence: str = ""
    recommended_use: str = ""
    notes: str = ""
    path: Optional[Path] = None

    def render_lines(self) -> Sequence[str]:
        lines = [
            "id: {0}".format(self.identifier),
            "memory_type: {0}".format(self.memory_type),
            "status: {0}".format(self.status),
            "scope_key: {0}".format(self.scope_key),
            "stage_name: {0}".format(self.stage_name or "any"),
            "polarity: {0}".format(self.polarity),
            "source_kind: {0}".format(self.source_kind),
            "occurrence_count: {0}".format(self.occurrence_count),
            "lesson: {0}".format(self.lesson),
        ]
        if self.path:
            lines.append("path: {0}".format(self.path))
        return lines


@dataclass
class MemoryController:
    """Store, promote, retrieve, and inspect framework memory."""

    project: FrameworkProject
    retrieval_limit: int = MAX_RETRIEVED_MEMORIES

    @classmethod
    def from_project_root(cls, root) -> "MemoryController":
        return cls(project=FrameworkProject.load(root))

    def record_execution_outcome(self, item_path, outcome: ExecutionOutcome) -> Sequence[MemoryEntry]:
        item = load_content_item(self._resolve_item_path(item_path))
        polarity = "positive" if outcome.success else "negative"
        lesson = (
            "Stage `{0}` reached `{1}` after {2} attempt(s).".format(
                outcome.stage,
                outcome.next_stage or outcome.stage,
                outcome.attempts_used,
            )
            if outcome.success
            else "Stage `{0}` blocked because: {1}.".format(
                outcome.stage,
                "; ".join(outcome.blockers) if outcome.blockers else "unknown blocker",
            )
        )
        evidence = outcome.summary or "No execution summary was provided."
        recommended_use = "Use this as item-local context when rerunning or debugging this content item."
        return tuple(
            filter(
                None,
                [
                    self._write_candidate(
                        memory_type="content_item_memory",
                        scope_key=item.identifier,
                        stage_name=outcome.stage,
                        polarity=polarity,
                        source_kind="execution",
                        source_ref=str(outcome.run_log_path or ""),
                        workflow=item.workflow,
                        creator_profile=item.creator_profile,
                        lesson=lesson,
                        evidence=evidence,
                        recommended_use=recommended_use,
                    )
                ],
            )
        )

    def record_review_outcome(self, item_path, outcome) -> Sequence[MemoryEntry]:
        item = load_content_item(self._resolve_item_path(item_path))
        if not outcome.note.strip():
            return ()

        polarity = "positive" if outcome.action in {"approve", "complete_human_stage"} else "negative"
        lesson = "Creator feedback on stage `{0}`: {1}".format(outcome.stage, outcome.note.strip())
        evidence = "Review action `{0}` moved the item to `{1}` with status `{2}`.".format(
            outcome.action,
            outcome.current_stage,
            outcome.status,
        )
        recommended_use = "Treat this as creator taste guidance before writing or approving similar artifacts."

        created = [
            self._write_candidate(
                memory_type="creator_memory",
                scope_key=item.creator_profile,
                stage_name=outcome.stage,
                polarity=polarity,
                source_kind="review",
                source_ref=str(outcome.review_log_path or ""),
                workflow=item.workflow,
                creator_profile=item.creator_profile,
                lesson=lesson,
                evidence=evidence,
                recommended_use=recommended_use,
            ),
            self._write_candidate(
                memory_type="content_item_memory",
                scope_key=item.identifier,
                stage_name=outcome.stage,
                polarity=polarity,
                source_kind="review",
                source_ref=str(outcome.review_log_path or ""),
                workflow=item.workflow,
                creator_profile=item.creator_profile,
                lesson=lesson,
                evidence=evidence,
                recommended_use="Use this as local context when revising or reviewing this item again.",
            ),
        ]
        return tuple(entry for entry in created if entry is not None)

    def record_eval_report(self, item_path, report: StageEvalReport) -> Sequence[MemoryEntry]:
        item = load_content_item(self._resolve_item_path(item_path))
        lesson = self._lesson_from_eval(report)
        if not lesson:
            return ()

        polarity = "positive" if report.verdict == "pass" else "negative"
        evidence = self._evidence_from_eval(report)
        recommended_use = "Use this as evaluation guidance before accepting similar stage outputs."

        created = [
            self._write_candidate(
                memory_type="workflow_memory",
                scope_key=item.workflow,
                stage_name=report.stage,
                polarity=polarity,
                source_kind="eval",
                source_ref=str(report.eval_log_path or ""),
                workflow=item.workflow,
                creator_profile=item.creator_profile,
                lesson=lesson,
                evidence=evidence,
                recommended_use=recommended_use,
            ),
            self._write_candidate(
                memory_type="pattern_memory",
                scope_key="global",
                stage_name=report.stage,
                polarity=polarity,
                source_kind="eval",
                source_ref=str(report.eval_log_path or ""),
                workflow=item.workflow,
                creator_profile=item.creator_profile,
                lesson=lesson,
                evidence=evidence,
                recommended_use="Reuse this pattern lesson when similar quality issues or strengths show up.",
            ),
        ]
        return tuple(entry for entry in created if entry is not None)

    def retrieve_notes_for_stage(
        self,
        *,
        item_id: str,
        creator_profile: str,
        workflow: str,
        stage_name: str,
        limit: Optional[int] = None,
    ) -> Sequence[str]:
        all_entries = []
        all_entries.extend(self._load_entries("creator_memory", creator_profile, statuses=("promoted",)))
        all_entries.extend(self._load_entries("workflow_memory", workflow, statuses=("promoted",)))
        all_entries.extend(self._load_entries("pattern_memory", "global", statuses=("promoted",)))
        all_entries.extend(self._load_entries("content_item_memory", item_id, statuses=("candidate", "promoted")))

        scoped = [
            entry
            for entry in all_entries
            if not entry.stage_name or entry.stage_name == stage_name
        ]
        scoped.sort(key=lambda entry: (entry.status != "promoted", entry.last_observed_at), reverse=True)

        selected = scoped[: max(limit or self.retrieval_limit, 0)]
        return tuple(
            "{0} [{1}/{2}]: {3}".format(
                entry.memory_type,
                entry.status,
                entry.polarity,
                entry.lesson,
            )
            for entry in selected
        )

    def list_entries(
        self,
        memory_type: Optional[str] = None,
        status: Optional[str] = None,
    ) -> Sequence[MemoryEntry]:
        root = self.project.root / "memory"
        if not root.exists():
            return ()

        selected_types = [memory_type] if memory_type else MEMORY_TYPES
        entries = []
        for chosen_type in selected_types:
            type_dir = root / chosen_type
            if not type_dir.exists():
                continue
            for scope_dir in sorted(path for path in type_dir.iterdir() if path.is_dir()):
                statuses = [status] if status else MEMORY_STATUSES
                for chosen_status in statuses:
                    status_dir = scope_dir / chosen_status
                    if not status_dir.exists():
                        continue
                    for path in sorted(status_dir.glob("*.md")):
                        entries.append(self._load_entry(path))
        return tuple(entries)

    def promote_entry(self, entry_path, note: str = "") -> MemoryEntry:
        entry = self._load_entry(self._resolve_path(entry_path))
        return self._move_entry(entry, new_status="promoted", note=note)

    def reject_entry(self, entry_path, note: str = "") -> MemoryEntry:
        entry = self._load_entry(self._resolve_path(entry_path))
        return self._move_entry(entry, new_status="rejected", note=note)

    def _write_candidate(
        self,
        *,
        memory_type: str,
        scope_key: str,
        stage_name: str,
        polarity: str,
        source_kind: str,
        source_ref: str,
        workflow: str,
        creator_profile: str,
        lesson: str,
        evidence: str,
        recommended_use: str,
    ) -> Optional[MemoryEntry]:
        if not lesson.strip():
            return None

        timestamp = now_text()
        fingerprint = fingerprint_for_lesson(memory_type, scope_key, stage_name, lesson)
        identifier = "{0}-{1}".format(datetime.now().strftime("%Y%m%d%H%M%S%f"), fingerprint[:12])
        path = self._status_dir(memory_type, scope_key, "candidate")
        path.mkdir(parents=True, exist_ok=True)
        file_path = path / "{0}.md".format(identifier)

        entry = MemoryEntry(
            identifier=identifier,
            memory_type=memory_type,
            status="candidate",
            scope_key=normalize_key(scope_key),
            stage_name=normalize_key(stage_name) if stage_name else "",
            polarity=polarity,
            source_kind=source_kind,
            source_ref=source_ref,
            fingerprint=fingerprint,
            occurrence_count=1,
            created_at=timestamp,
            last_observed_at=timestamp,
            workflow=workflow,
            creator_profile=creator_profile,
            lesson=lesson.strip(),
            evidence=evidence.strip(),
            recommended_use=recommended_use.strip(),
            path=file_path,
        )
        self._write_entry(entry)
        self._auto_promote_if_ready(entry)
        return entry

    def _auto_promote_if_ready(self, entry: MemoryEntry) -> None:
        if entry.memory_type not in AUTO_PROMOTE_TYPES:
            return

        matching = [
            candidate
            for candidate in self._load_entries(entry.memory_type, entry.scope_key, statuses=("candidate",))
            if candidate.fingerprint == entry.fingerprint
        ]
        if len(matching) < 2:
            return

        promoted_existing = [
            promoted
            for promoted in self._load_entries(entry.memory_type, entry.scope_key, statuses=("promoted",))
            if promoted.fingerprint == entry.fingerprint
        ]
        if promoted_existing:
            promoted = promoted_existing[0]
            updated = MemoryEntry(
                identifier=promoted.identifier,
                memory_type=promoted.memory_type,
                status="promoted",
                scope_key=promoted.scope_key,
                stage_name=promoted.stage_name,
                polarity=promoted.polarity,
                source_kind=promoted.source_kind,
                source_ref=promoted.source_ref,
                fingerprint=promoted.fingerprint,
                occurrence_count=promoted.occurrence_count + len(matching),
                created_at=promoted.created_at,
                last_observed_at=now_text(),
                workflow=promoted.workflow,
                creator_profile=promoted.creator_profile,
                lesson=promoted.lesson,
                evidence=promoted.evidence,
                recommended_use=promoted.recommended_use,
                notes=promoted.notes,
                path=promoted.path,
            )
            self._write_entry(updated)
            for candidate in matching:
                self._move_entry(candidate, new_status="archived", note="auto-promoted into existing promoted memory")
            return

        base = matching[0]
        promoted = MemoryEntry(
            identifier="{0}-promoted".format(base.identifier),
            memory_type=base.memory_type,
            status="promoted",
            scope_key=base.scope_key,
            stage_name=base.stage_name,
            polarity=base.polarity,
            source_kind=base.source_kind,
            source_ref=base.source_ref,
            fingerprint=base.fingerprint,
            occurrence_count=len(matching),
            created_at=base.created_at,
            last_observed_at=now_text(),
            workflow=base.workflow,
            creator_profile=base.creator_profile,
            lesson=base.lesson,
            evidence=base.evidence,
            recommended_use=base.recommended_use,
            notes="auto-promoted after repeated observations",
            path=self._status_dir(base.memory_type, base.scope_key, "promoted") / "{0}.md".format(base.identifier),
        )
        promoted.path.parent.mkdir(parents=True, exist_ok=True)
        self._write_entry(promoted)
        for candidate in matching:
            self._move_entry(candidate, new_status="archived", note="auto-promoted after repeated observations")

    def _move_entry(self, entry: MemoryEntry, new_status: str, note: str = "") -> MemoryEntry:
        new_path = self._status_dir(entry.memory_type, entry.scope_key, new_status)
        new_path.mkdir(parents=True, exist_ok=True)
        target_path = new_path / entry.path.name
        updated_notes = "\n".join(filter(None, [entry.notes.strip(), note.strip()])).strip()
        updated = MemoryEntry(
            identifier=entry.identifier,
            memory_type=entry.memory_type,
            status=new_status,
            scope_key=entry.scope_key,
            stage_name=entry.stage_name,
            polarity=entry.polarity,
            source_kind=entry.source_kind,
            source_ref=entry.source_ref,
            fingerprint=entry.fingerprint,
            occurrence_count=entry.occurrence_count,
            created_at=entry.created_at,
            last_observed_at=now_text(),
            workflow=entry.workflow,
            creator_profile=entry.creator_profile,
            lesson=entry.lesson,
            evidence=entry.evidence,
            recommended_use=entry.recommended_use,
            notes=updated_notes,
            path=target_path,
        )
        self._write_entry(updated)
        if entry.path.exists() and entry.path.resolve() != target_path.resolve():
            entry.path.unlink()
        return updated

    def _load_entries(
        self,
        memory_type: str,
        scope_key: str,
        *,
        statuses: Sequence[str],
    ) -> Sequence[MemoryEntry]:
        entries = []
        for status in statuses:
            directory = self._status_dir(memory_type, scope_key, status)
            if not directory.exists():
                continue
            for path in sorted(directory.glob("*.md")):
                entries.append(self._load_entry(path))
        return tuple(entries)

    def _load_entry(self, path: Path) -> MemoryEntry:
        metadata, body = parse_markdown_document(path.read_text(encoding="utf-8"))
        sections = parse_sections(body)
        return MemoryEntry(
            identifier=str(metadata.get("id", path.stem)),
            memory_type=str(metadata.get("memory_type", "")).strip(),
            status=str(metadata.get("status", "candidate")).strip(),
            scope_key=str(metadata.get("scope_key", "")).strip(),
            stage_name=normalize_key(str(metadata.get("stage_name", "")).strip()) if metadata.get("stage_name") else "",
            polarity=str(metadata.get("polarity", "neutral")).strip(),
            source_kind=str(metadata.get("source_kind", "")).strip(),
            source_ref=str(metadata.get("source_ref", "")).strip(),
            fingerprint=str(metadata.get("fingerprint", "")).strip(),
            occurrence_count=int(metadata.get("occurrence_count", 1)),
            created_at=str(metadata.get("created_at", "")).strip(),
            last_observed_at=str(metadata.get("last_observed_at", "")).strip(),
            workflow=str(metadata.get("workflow", "")).strip(),
            creator_profile=str(metadata.get("creator_profile", "")).strip(),
            lesson=sections.get("Lesson", ""),
            evidence=sections.get("Evidence", ""),
            recommended_use=sections.get("Recommended Use", ""),
            notes=sections.get("Notes", ""),
            path=path.resolve(),
        )

    def _write_entry(self, entry: MemoryEntry) -> None:
        metadata = {
            "id": entry.identifier,
            "memory_type": entry.memory_type,
            "status": entry.status,
            "scope_key": entry.scope_key,
            "stage_name": entry.stage_name,
            "polarity": entry.polarity,
            "source_kind": entry.source_kind,
            "source_ref": entry.source_ref,
            "fingerprint": entry.fingerprint,
            "occurrence_count": entry.occurrence_count,
            "created_at": entry.created_at,
            "last_observed_at": entry.last_observed_at,
            "workflow": entry.workflow,
            "creator_profile": entry.creator_profile,
        }
        sections = {
            "Lesson": entry.lesson or "_None._",
            "Evidence": entry.evidence or "_None._",
            "Recommended Use": entry.recommended_use or "_None._",
            "Notes": entry.notes or "_None._",
        }
        entry.path.write_text(render_markdown_document(metadata, sections), encoding="utf-8")

    def _status_dir(self, memory_type: str, scope_key: str, status: str) -> Path:
        if memory_type not in MEMORY_TYPES:
            raise ValueError("unknown memory type '{0}'".format(memory_type))
        if status not in MEMORY_STATUSES:
            raise ValueError("unknown memory status '{0}'".format(status))
        return self.project.root / "memory" / memory_type / normalize_key(scope_key) / status

    def _lesson_from_eval(self, report: StageEvalReport) -> str:
        if report.improvement_notes:
            return report.improvement_notes[0]
        if report.blockers:
            return report.blockers[0]
        if report.verdict == "pass" and report.dimension_results:
            strongest = max(report.dimension_results, key=lambda result: result.score)
            return "Stage `{0}` met `{1}` expectations strongly.".format(report.stage, strongest.label)
        if report.warnings:
            return report.warnings[0]
        return ""

    def _evidence_from_eval(self, report: StageEvalReport) -> str:
        return "Eval verdict `{0}` with score `{1}`. Top notes: {2}".format(
            report.verdict,
            report.total_score,
            "; ".join(report.improvement_notes or report.warnings or report.blockers or ("none",)),
        )

    def _resolve_item_path(self, item_path) -> Path:
        path = Path(item_path)
        if path.is_absolute():
            return path
        return (self.project.root / path).resolve()

    def _resolve_path(self, path_like) -> Path:
        path = Path(path_like)
        if path.is_absolute():
            return path
        return (self.project.root / path).resolve()


def fingerprint_for_lesson(memory_type: str, scope_key: str, stage_name: str, lesson: str) -> str:
    raw = "{0}|{1}|{2}|{3}".format(memory_type, normalize_key(scope_key), normalize_key(stage_name), normalize_key(lesson))
    return normalize_key(raw)


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
