"""Rule-based stage evaluation runtime."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Mapping, Optional, Sequence

from .contracts import (
    ContractValidationResult,
    EvalDimensionResult,
    ExecutionPacket,
    StageEvalDefinition,
    StageEvalReport,
    WorkerResult,
)
from .frontmatter import render_markdown_document
from .memory import MemoryController
from .project import FrameworkProject, load_content_item


PLACEHOLDER_PHRASES = (
    "pending refinement",
    "replace this scaffold",
    "placeholder",
    "intentionally empty in the scaffold",
    "_none._",
)


@dataclass
class EvaluationEngine:
    """Evaluate stage artifacts using contract, policy, and rubric rules."""

    project: FrameworkProject
    memory_controller: MemoryController

    @classmethod
    def from_project_root(cls, root) -> "EvaluationEngine":
        project = FrameworkProject.load(root)
        return cls(project=project, memory_controller=MemoryController(project=project))

    def evaluate_execution(
        self,
        item_path,
        packet: ExecutionPacket,
        result: WorkerResult,
        validation: ContractValidationResult,
    ) -> StageEvalReport:
        definition = self._require_definition(packet.workflow.eval_pack, packet.stage.name)
        artifact_sections = {
            section_name: result.writes.get(section_name, "")
            for section_name in self._artifact_section_names(packet.stage.writes_sections, definition)
        }
        report = self._build_report(
            item_id=packet.item.identifier,
            title=packet.item.title,
            workflow=packet.workflow.name,
            stage=packet.stage.name,
            source="execution",
            definition=definition,
            read_sections=packet.read_sections,
            artifact_sections=artifact_sections,
            summary=result.summary,
            validation=validation,
        )
        return self._persist_report(self._resolve_item_path(item_path), report)

    def evaluate_item_stage(self, item_path, stage_name: Optional[str] = None, source: str = "on_demand") -> StageEvalReport:
        resolved_item_path = self._resolve_item_path(item_path)
        item = load_content_item(resolved_item_path)
        workflow = self.project.require_workflow(item.workflow)
        creator_profile = self.project.require_creator_profile(item.creator_profile)
        stage = workflow.require_stage(stage_name or item.current_stage)
        definition = self._require_definition(workflow.eval_pack, stage.name)

        artifact_sections = {
            section_name: item.sections.get(section_name, "")
            for section_name in self._artifact_section_names(stage.writes_sections, definition)
        }
        validation = self._validate_stored_sections(definition, artifact_sections)
        report = self._build_report(
            item_id=item.identifier,
            title=item.title,
            workflow=workflow.name,
            stage=stage.name,
            source=source,
            definition=definition,
            read_sections={name: item.sections.get(name, "") for name in stage.reads_sections},
            artifact_sections=artifact_sections,
            summary="evaluated stored artifact for stage '{0}' with creator profile '{1}'".format(
                stage.name,
                creator_profile.title,
            ),
            validation=validation,
        )
        return self._persist_report(resolved_item_path, report)

    def _build_report(
        self,
        *,
        item_id: str,
        title: str,
        workflow: str,
        stage: str,
        source: str,
        definition: StageEvalDefinition,
        read_sections: Mapping[str, str],
        artifact_sections: Mapping[str, str],
        summary: str,
        validation: ContractValidationResult,
    ) -> StageEvalReport:
        policy_blockers, policy_warnings = self._run_policy_checks(read_sections, artifact_sections, summary)
        dimension_results = self._score_dimensions(definition, read_sections, artifact_sections)
        total_score = self._total_score(dimension_results)
        rubric_passed = total_score >= definition.rubric_threshold
        verdict = self._verdict_for(
            contract_passed=validation.valid,
            policy_passed=not policy_blockers,
            rubric_passed=rubric_passed,
            allow_warn_below_threshold=definition.allow_warn_below_threshold,
        )
        improvement_notes = self._build_improvement_notes(
            definition=definition,
            artifact_sections=artifact_sections,
            dimension_results=dimension_results,
            validation=validation,
            policy_blockers=policy_blockers,
            rubric_passed=rubric_passed,
        )
        recommended_next_action = self._recommended_next_action(verdict, improvement_notes)
        warnings = list(policy_warnings)
        warnings.extend(
            "rubric threshold not met for stage '{0}'".format(stage)
            for _ in [1]
            if not rubric_passed
        )

        return StageEvalReport(
            item_id=item_id,
            title=title,
            workflow=workflow,
            stage=stage,
            source=source,
            verdict=verdict,
            total_score=total_score,
            rubric_threshold=definition.rubric_threshold,
            rubric_passed=rubric_passed,
            contract_passed=validation.valid,
            policy_passed=not policy_blockers,
            dimension_results=tuple(dimension_results),
            blockers=tuple(list(validation.missing_writes) + list(policy_blockers)),
            warnings=tuple(warnings),
            improvement_notes=tuple(improvement_notes),
            recommended_next_action=recommended_next_action,
        )

    def _require_definition(self, eval_pack_name: str, stage_name: str) -> StageEvalDefinition:
        pack = self.project.require_eval_pack(eval_pack_name)
        return pack.require_definition(stage_name)

    def _artifact_section_names(self, fallback_sections: Sequence[str], definition: StageEvalDefinition) -> Sequence[str]:
        if definition.artifact_sections:
            return definition.artifact_sections
        return fallback_sections

    def _validate_stored_sections(
        self,
        definition: StageEvalDefinition,
        artifact_sections: Mapping[str, str],
    ) -> ContractValidationResult:
        missing = [
            section_name
            for section_name in self._artifact_section_names(tuple(artifact_sections.keys()), definition)
            if not artifact_sections.get(section_name, "").strip()
        ]
        return ContractValidationResult(
            valid=not missing,
            missing_writes=tuple(missing),
            notes=tuple(),
        )

    def _run_policy_checks(
        self,
        read_sections: Mapping[str, str],
        artifact_sections: Mapping[str, str],
        summary: str,
    ) -> tuple[Sequence[str], Sequence[str]]:
        blockers = []
        warnings = []

        if not summary.strip():
            blockers.append("policy check failed: missing summary or evaluator context")

        if read_sections and not any(text.strip() for text in read_sections.values()):
            blockers.append("policy check failed: no readable stage inputs were available")

        placeholder_hits = self._placeholder_hits(artifact_sections)
        if placeholder_hits:
            warnings.append(
                "policy warning: placeholder or scaffold language detected ({0} hit(s))".format(placeholder_hits)
            )

        return tuple(blockers), tuple(warnings)

    def _score_dimensions(
        self,
        definition: StageEvalDefinition,
        read_sections: Mapping[str, str],
        artifact_sections: Mapping[str, str],
    ) -> Sequence[EvalDimensionResult]:
        artifact_text = self._joined_text(artifact_sections)
        read_text = self._joined_text(read_sections)
        total_length = len(artifact_text)
        heading_count = self._count_lines(artifact_sections, "#")
        bullet_count = self._count_lines(artifact_sections, "- ")
        placeholder_hits = self._placeholder_hits(artifact_sections)
        input_coverage = self._coverage_ratio(read_sections)

        results = []
        for dimension in definition.dimensions:
            keyword_score = self._keyword_score(artifact_text, dimension)
            richness_score = min(100, int((total_length / 1200) * 100))
            structure_score = min(100, heading_count * 10 + bullet_count * 4)
            alignment_score = 100 if not read_sections else int(input_coverage * 100)

            score = int(
                richness_score * 0.35
                + structure_score * 0.25
                + keyword_score * 0.25
                + alignment_score * 0.15
            )
            score -= min(placeholder_hits * 6, 24)
            score = max(0, min(100, score))

            notes = []
            if keyword_score < 50 and dimension.keywords:
                notes.append("keyword coverage was weak for {0}".format(dimension.label))
            if placeholder_hits:
                notes.append("placeholder language reduced the rubric score")
            if not artifact_text.strip():
                notes.append("artifact content was empty")
            if not read_text.strip() and read_sections:
                notes.append("input sections were empty")

            results.append(
                EvalDimensionResult(
                    name=dimension.name,
                    label=dimension.label,
                    score=score,
                    weight=dimension.weight,
                    notes=tuple(note for note in notes if note),
                )
            )

        return results

    def _total_score(self, dimension_results: Sequence[EvalDimensionResult]) -> int:
        if not dimension_results:
            return 0
        total_weight = sum(max(result.weight, 1) for result in dimension_results)
        weighted_score = sum(result.score * max(result.weight, 1) for result in dimension_results)
        return int(round(weighted_score / total_weight))

    def _verdict_for(
        self,
        *,
        contract_passed: bool,
        policy_passed: bool,
        rubric_passed: bool,
        allow_warn_below_threshold: bool,
    ) -> str:
        if not contract_passed or not policy_passed:
            return "fail"
        if rubric_passed:
            return "pass"
        if allow_warn_below_threshold:
            return "warn"
        return "revise"

    def _build_improvement_notes(
        self,
        *,
        definition: StageEvalDefinition,
        artifact_sections: Mapping[str, str],
        dimension_results: Sequence[EvalDimensionResult],
        validation: ContractValidationResult,
        policy_blockers: Sequence[str],
        rubric_passed: bool,
    ) -> Sequence[str]:
        notes = []
        if validation.missing_writes:
            notes.append(
                "fill all required artifact sections: {0}".format(", ".join(validation.missing_writes))
            )
        if policy_blockers:
            notes.append("resolve policy blockers before advancing this stage")
        if self._placeholder_hits(artifact_sections):
            notes.append("replace scaffold placeholders with concrete creator-specific content")
        if not rubric_passed:
            for result in sorted(dimension_results, key=lambda value: value.score)[:2]:
                notes.append(
                    "improve `{0}` because it scored {1}/{2}".format(
                        result.label,
                        result.score,
                        100,
                    )
                )
        if definition.lightweight and not notes:
            notes.append("light human-stage eval passed; keep this as a structural check only")
        return notes

    def _recommended_next_action(self, verdict: str, improvement_notes: Sequence[str]) -> str:
        if verdict == "pass":
            return "continue to the next stage"
        if verdict == "warn":
            return "continue, but review the warnings and improvement notes soon"
        if verdict == "revise":
            return "revise the stage artifact before relying on it for autonomous progression"
        if improvement_notes:
            return "stop and fix the blocking issues before rerunning the stage"
        return "stop and review the stage manually"

    def _keyword_score(self, artifact_text: str, dimension) -> int:
        if not dimension.keywords:
            return 75 if artifact_text.strip() else 0
        lowered = artifact_text.lower()
        hits = sum(1 for keyword in dimension.keywords if keyword.lower() in lowered)
        return int((hits / len(dimension.keywords)) * 100)

    def _joined_text(self, sections: Mapping[str, str]) -> str:
        return "\n".join(value for value in sections.values() if value).strip()

    def _coverage_ratio(self, sections: Mapping[str, str]) -> float:
        if not sections:
            return 1.0
        populated = sum(1 for value in sections.values() if value.strip())
        return populated / len(sections)

    def _count_lines(self, sections: Mapping[str, str], prefix: str) -> int:
        count = 0
        for text in sections.values():
            for raw_line in text.splitlines():
                if raw_line.strip().startswith(prefix):
                    count += 1
        return count

    def _placeholder_hits(self, sections: Mapping[str, str]) -> int:
        lowered = self._joined_text(sections).lower()
        return sum(lowered.count(phrase) for phrase in PLACEHOLDER_PHRASES)

    def _persist_report(self, item_path: Path, report: StageEvalReport) -> StageEvalReport:
        log_path = self._write_eval_log(item_path, report)
        updated_report = StageEvalReport(
            item_id=report.item_id,
            title=report.title,
            workflow=report.workflow,
            stage=report.stage,
            source=report.source,
            verdict=report.verdict,
            total_score=report.total_score,
            rubric_threshold=report.rubric_threshold,
            rubric_passed=report.rubric_passed,
            contract_passed=report.contract_passed,
            policy_passed=report.policy_passed,
            dimension_results=report.dimension_results,
            blockers=report.blockers,
            warnings=report.warnings,
            improvement_notes=report.improvement_notes,
            recommended_next_action=report.recommended_next_action,
            eval_log_path=log_path,
        )
        self._update_content_item_eval_summary(item_path, updated_report)
        self.memory_controller.record_eval_report(item_path, updated_report)
        return updated_report

    def _write_eval_log(self, item_path: Path, report: StageEvalReport) -> Path:
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        eval_dir = self.project.root / "eval_runs" / report.item_id / report.stage
        eval_dir.mkdir(parents=True, exist_ok=True)
        path = eval_dir / "{0}-{1}.md".format(timestamp, report.source)

        metadata = {
            "item_id": report.item_id,
            "title": report.title,
            "workflow": report.workflow,
            "stage": report.stage,
            "source": report.source,
            "verdict": report.verdict,
            "total_score": report.total_score,
            "rubric_threshold": report.rubric_threshold,
            "contract_passed": report.contract_passed,
            "policy_passed": report.policy_passed,
            "rubric_passed": report.rubric_passed,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        sections = {
            "Dimension Scores": self._render_dimension_scores(report.dimension_results),
            "Blockers": self._render_bullets(report.blockers),
            "Warnings": self._render_bullets(report.warnings),
            "Improvement Notes": self._render_bullets(report.improvement_notes),
            "Recommended Next Action": report.recommended_next_action or "_None._",
        }
        path.write_text(render_markdown_document(metadata, sections), encoding="utf-8")
        return path

    def _update_content_item_eval_summary(self, item_path: Path, report: StageEvalReport) -> None:
        item = load_content_item(item_path)
        metadata = dict(item.metadata)
        sections = dict(item.sections)

        metadata["last_eval_stage"] = report.stage
        metadata["last_eval_verdict"] = report.verdict
        metadata["last_eval_score"] = report.total_score
        metadata["last_eval_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if report.eval_log_path:
            metadata["last_eval_log"] = relative_to_project(report.eval_log_path, self.project.root)

        summary = sections.get("Eval Summary", "").strip()
        line = "- {0}: stage `{1}` evaluated from `{2}` with verdict `{3}` and score `{4}`. eval log: `{5}`".format(
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            report.stage,
            report.source,
            report.verdict,
            report.total_score,
            report.eval_log_path.name if report.eval_log_path else "not-written",
        )
        sections["Eval Summary"] = "{0}\n{1}".format(summary, line).strip()
        item_path.write_text(render_markdown_document(metadata, sections), encoding="utf-8")

    def _render_dimension_scores(self, dimension_results: Sequence[EvalDimensionResult]) -> str:
        if not dimension_results:
            return "_None._"
        lines = []
        for result in dimension_results:
            lines.append("- {0}: {1}/{2}".format(result.label, result.score, 100))
            for note in result.notes:
                lines.append("  - {0}".format(note))
        return "\n".join(lines)

    def _render_bullets(self, values: Sequence[str]) -> str:
        if not values:
            return "_None._"
        return "\n".join("- {0}".format(value) for value in values)

    def _resolve_item_path(self, item_path) -> Path:
        path = Path(item_path)
        if path.is_absolute():
            return path
        return (self.project.root / path).resolve()


def relative_to_project(path: Path, project_root: Path) -> str:
    resolved_path = path.resolve()
    resolved_root = project_root.resolve()
    try:
        return str(resolved_path.relative_to(resolved_root))
    except ValueError:
        return str(resolved_path)
