"""Lock state, logging, and enforcement helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Mapping, Optional, Sequence

from .contracts import bool_from_metadata, normalize_key
from .frontmatter import render_markdown_document
from .project import FrameworkProject, load_content_item


@dataclass(frozen=True)
class LockSnapshot:
    """Current lock state for one content item."""

    item_id: str
    title: str
    locked_sections: Sequence[str]
    autonomous_mode: bool
    last_lock_action: str = ""
    last_lock_at: str = ""
    last_lock_log: str = ""
    lock_source_action: str = ""

    def render_lines(self) -> Sequence[str]:
        lines = [
            "item_id: {0}".format(self.item_id),
            "title: {0}".format(self.title),
            "autonomous_mode: {0}".format("true" if self.autonomous_mode else "false"),
            "locked_sections: {0}".format(", ".join(self.locked_sections) if self.locked_sections else "none"),
        ]
        if self.last_lock_action:
            lines.append("last_lock_action: {0}".format(self.last_lock_action))
        if self.last_lock_at:
            lines.append("last_lock_at: {0}".format(self.last_lock_at))
        if self.last_lock_log:
            lines.append("last_lock_log: {0}".format(self.last_lock_log))
        if self.lock_source_action:
            lines.append("lock_source_action: {0}".format(self.lock_source_action))
        return lines


@dataclass(frozen=True)
class LockActionResult:
    """Result of one lock or unlock command."""

    item_id: str
    title: str
    action: str
    sections: Sequence[str]
    success: bool
    autonomous_mode: bool
    log_path: Optional[Path] = None
    note: str = ""
    source_action: str = ""

    def render_lines(self) -> Sequence[str]:
        lines = [
            "item_id: {0}".format(self.item_id),
            "title: {0}".format(self.title),
            "action: {0}".format(self.action),
            "success: {0}".format("true" if self.success else "false"),
            "autonomous_mode: {0}".format("true" if self.autonomous_mode else "false"),
            "sections: {0}".format(", ".join(self.sections) if self.sections else "none"),
        ]
        if self.source_action:
            lines.append("source_action: {0}".format(self.source_action))
        if self.note:
            lines.append("note: {0}".format(self.note))
        if self.log_path:
            lines.append("lock_log: {0}".format(self.log_path))
        return lines


@dataclass
class LockController:
    """Manage lock state for content items."""

    project: FrameworkProject

    @classmethod
    def from_project_root(cls, root) -> "LockController":
        return cls(project=FrameworkProject.load(root))

    def list_locks(self, item_path) -> LockSnapshot:
        item_path = self._resolve_item_path(item_path)
        item = load_content_item(item_path)
        metadata = item.metadata
        return LockSnapshot(
            item_id=item.identifier,
            title=item.title,
            locked_sections=tuple(get_locked_sections(metadata)),
            autonomous_mode=is_autonomous_mode(metadata),
            last_lock_action=str(metadata.get("last_lock_action", "")).strip(),
            last_lock_at=str(metadata.get("last_lock_at", "")).strip(),
            last_lock_log=str(metadata.get("last_lock_log", "")).strip(),
            lock_source_action=str(metadata.get("lock_source_action", "")).strip(),
        )

    def lock_sections(
        self,
        item_path,
        section_names: Sequence[str],
        source_action: str,
        note: str = "",
    ) -> LockActionResult:
        return self._apply(
            item_path=item_path,
            action="lock",
            section_names=section_names,
            source_action=source_action,
            note=note,
        )

    def unlock_sections(
        self,
        item_path,
        section_names: Sequence[str],
        source_action: str,
        note: str = "",
    ) -> LockActionResult:
        return self._apply(
            item_path=item_path,
            action="unlock",
            section_names=section_names,
            source_action=source_action,
            note=note,
        )

    def _apply(
        self,
        item_path,
        action: str,
        section_names: Sequence[str],
        source_action: str,
        note: str,
    ) -> LockActionResult:
        item_path = self._resolve_item_path(item_path)
        item = load_content_item(item_path)
        metadata = dict(item.metadata)
        normalized_sections = normalize_sections(section_names)
        current_locked = get_locked_sections(metadata)

        if action == "lock":
            new_locked = sorted(set(current_locked).union(normalized_sections))
        elif action == "unlock":
            new_locked = [section for section in current_locked if section not in normalized_sections]
        else:
            raise ValueError("unknown lock action '{0}'".format(action))

        log_path = self._write_lock_log(
            item=item,
            action=action,
            section_names=normalized_sections,
            source_action=source_action,
            note=note,
        )

        metadata["locked_sections"] = new_locked
        metadata["last_lock_action"] = action
        metadata["last_lock_at"] = timestamp_text()
        metadata["last_lock_log"] = relative_to_project(log_path, self.project.root)
        metadata["lock_source_action"] = source_action

        item_path.write_text(render_markdown_document(metadata, item.sections), encoding="utf-8")
        return LockActionResult(
            item_id=item.identifier,
            title=item.title,
            action=action,
            sections=tuple(normalized_sections),
            success=True,
            autonomous_mode=is_autonomous_mode(metadata),
            log_path=log_path,
            note=note,
            source_action=source_action,
        )

    def _write_lock_log(
        self,
        item,
        action: str,
        section_names: Sequence[str],
        source_action: str,
        note: str,
    ) -> Path:
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        lock_dir = self.project.root / "locks" / item.identifier
        lock_dir.mkdir(parents=True, exist_ok=True)
        path = lock_dir / "{0}-{1}.md".format(timestamp, action)

        metadata = {
            "item_id": item.identifier,
            "title": item.title,
            "action": action,
            "created_at": timestamp_text(),
            "source_action": source_action,
        }
        sections = {
            "Sections": render_bullets(section_names),
            "Note": note or "_No note provided._",
            "Current Locked Sections Before Action": render_bullets(get_locked_sections(item.metadata)),
        }
        path.write_text(render_markdown_document(metadata, sections), encoding="utf-8")
        return path

    def _resolve_item_path(self, item_path) -> Path:
        path = Path(item_path)
        if path.is_absolute():
            return path
        return (self.project.root / path).resolve()


def get_locked_sections(metadata: Mapping[str, object]) -> list[str]:
    """Read normalized locked sections from frontmatter metadata."""

    raw = metadata.get("locked_sections", [])
    if isinstance(raw, str):
        if not raw.strip():
            return []
        raw_values = [raw]
    else:
        raw_values = [str(value) for value in raw]
    return normalize_sections(raw_values)


def normalize_sections(section_names: Iterable[str]) -> list[str]:
    """Normalize section names while preserving readability."""

    seen = {}
    for raw_name in section_names:
        stripped = str(raw_name).strip()
        if not stripped:
            continue
        key = normalize_key(stripped)
        seen[key] = stripped
    return [seen[key] for key in sorted(seen)]


def is_autonomous_mode(metadata: Mapping[str, object]) -> bool:
    """Whether automation may intentionally bypass lock enforcement."""

    if bool_from_metadata(metadata, "autonomous_mode", False):
        return True
    review_mode = str(metadata.get("review_mode", "")).strip().lower()
    return review_mode == "auto_approve"


def find_locked_write_conflicts(
    metadata: Mapping[str, object],
    target_sections: Sequence[str],
) -> Sequence[str]:
    """Return write sections that are locked for automation."""

    if is_autonomous_mode(metadata):
        return ()
    locked = set(get_locked_sections(metadata))
    return tuple(section for section in target_sections if section in locked)


def render_bullets(values: Sequence[str]) -> str:
    if not values:
        return "_None._"
    return "\n".join("- {0}".format(value) for value in values)


def timestamp_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def relative_to_project(path: Path, project_root: Path) -> str:
    resolved_path = path.resolve()
    resolved_root = project_root.resolve()
    try:
        return str(resolved_path.relative_to(resolved_root))
    except ValueError:
        return str(resolved_path)
