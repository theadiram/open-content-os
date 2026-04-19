"""Execution runtime for one real framework stage run."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Mapping, Optional

from .contracts import (
    ContractValidationResult,
    ExecutionOutcome,
    ExecutionPacket,
    WorkerResult,
    bool_from_metadata,
)
from .evidence import EvidenceStore
from .evaluation import EvaluationEngine
from .locks import find_locked_write_conflicts
from .memory import MemoryController
from .orchestrator import WorkflowOrchestrator
from .project import FrameworkProject, load_content_item
from .tooling import ProviderRegistry, resolve_stage_capabilities
from .workers import BaseWorker
from .worker_loading import build_worker_registry
from .writer import persist_execution_outcome


@dataclass
class StageExecutor:
    """Execute one workflow stage in-process."""

    project: FrameworkProject
    worker_registry: Mapping[str, BaseWorker]
    evaluator: EvaluationEngine
    memory_controller: MemoryController
    provider_registry: ProviderRegistry
    evidence_store: EvidenceStore
    max_retries: int = 2

    @classmethod
    def from_project_root(cls, root) -> "StageExecutor":
        project = FrameworkProject.load(root)
        return cls(
            project=project,
            worker_registry=build_worker_registry(project.root, project.config),
            evaluator=EvaluationEngine.from_project_root(root),
            memory_controller=MemoryController.from_project_root(root),
            provider_registry=ProviderRegistry.build_default(),
            evidence_store=EvidenceStore.from_project_root(root),
        )

    def execute_item(self, item_path) -> ExecutionOutcome:
        resolved_path = self._resolve_item_path(item_path)
        item = load_content_item(resolved_path)
        workflow = self.project.require_workflow(item.workflow)
        creator_profile = self.project.require_creator_profile(item.creator_profile)
        skill_pack = self.project.require_skill_pack(workflow.skill_pack)
        stage = workflow.require_stage(item.current_stage or workflow.entry_stage)

        plan = WorkflowOrchestrator(project=self.project).plan_for_item(resolved_path)
        if not plan.is_ready:
            blocked_outcome = ExecutionOutcome(
                item_id=item.identifier,
                title=item.title,
                workflow=workflow.name,
                stage=stage.name,
                agent_role=stage.agent_role,
                success=False,
                attempts_used=0,
                next_stage=stage.name,
                status="blocked",
                human_review_required=bool_from_metadata(item.metadata, "human_review_required", False),
                blockers=tuple(plan.blockers),
                notes=tuple(plan.notes),
                summary="stage could not execute because the orchestrator found blockers",
                recommended_next_action="clear the blockers and rerun the same stage",
            )
            persisted = persist_execution_outcome(
                self.project.root,
                resolved_path,
                workflow,
                blocked_outcome,
                update_item=False,
            )
            self.memory_controller.record_execution_outcome(resolved_path, persisted)
            return persisted

        worker = self._require_worker(stage.agent_role)
        last_validation = ContractValidationResult(valid=False, notes=("stage did not run",))
        last_eval_report = None
        last_result: Optional[WorkerResult] = None
        last_runtime_blockers: list[str] = []

        for attempt_number in range(1, self.max_retries + 2):
            allowed_capabilities = tuple(resolve_stage_capabilities(stage))
            evidence_refs = self.evidence_store.list_stage_references(item.identifier, stage.name, limit=5)
            packet = ExecutionPacket(
                item=item,
                workflow=workflow,
                stage=stage,
                creator_profile=creator_profile,
                skill_pack=skill_pack,
                read_sections={name: item.sections.get(name, "") for name in stage.reads_sections},
                required_skills={skill_id: skill_pack.require_template(skill_id) for skill_id in stage.required_skills},
                attempt_number=attempt_number,
                max_attempts=self.max_retries + 1,
                locked_sections=tuple(self._locked_sections_from_item(item)),
                notes=tuple(plan.notes),
                memory_notes=self.memory_controller.retrieve_notes_for_stage(
                    item_id=item.identifier,
                    creator_profile=item.creator_profile,
                    workflow=item.workflow,
                    stage_name=stage.name,
                ),
                allowed_capabilities=allowed_capabilities,
                evidence_refs=evidence_refs,
                toolbox=self.provider_registry.build_toolbox(
                    evidence_store=self.evidence_store,
                    item_id=item.identifier,
                    stage_name=stage.name,
                    worker_role=stage.agent_role,
                    allowed_capabilities=allowed_capabilities,
                ),
            )
            try:
                raw_result = worker.run(packet)
                result = parse_worker_result(raw_result)
            except Exception as exc:
                last_runtime_blockers = (
                    ["worker `{0}` failed: {1}".format(stage.agent_role, exc)]
                )
                last_validation = ContractValidationResult(
                    valid=False,
                    notes=tuple(last_runtime_blockers),
                )
                continue
            validation = validate_worker_result(packet, result)
            lock_conflicts = find_locked_write_conflicts(item.metadata, tuple(result.writes.keys()))
            eval_report = self.evaluator.evaluate_execution(resolved_path, packet, result, validation)

            last_result = result
            last_validation = validation
            if lock_conflicts:
                eval_report = replace(
                    eval_report,
                    verdict="fail",
                    policy_passed=False,
                    blockers=tuple(list(eval_report.blockers) + ["locked write conflict: {0}".format(", ".join(lock_conflicts))]),
                )
            last_eval_report = eval_report

            if validation.valid and not eval_report.should_block_for_acceptance(
                autonomous_mode=bool_from_metadata(item.metadata, "autonomous_mode", False)
                or str(item.metadata.get("review_mode", "")).strip().lower() == "auto_approve"
            ):
                next_stage = stage.next_stage or stage.name
                next_stage_spec = workflow.stages.get(next_stage)
                success_outcome = ExecutionOutcome(
                    item_id=item.identifier,
                    title=item.title,
                    workflow=workflow.name,
                    stage=stage.name,
                    agent_role=stage.agent_role,
                    success=True,
                    attempts_used=attempt_number,
                    next_stage=next_stage,
                    status="ready" if next_stage_spec and next_stage_spec.terminal else "active",
                    human_review_required=bool(next_stage_spec.human_owned) if next_stage_spec else False,
                    write_sections=result.writes,
                    summary=result.summary,
                    confidence=result.confidence,
                    assumptions=tuple(result.assumptions),
                    risks=tuple(result.risks),
                    recommended_next_action=result.recommended_next_action,
                    warnings=tuple(result.warnings) + tuple(eval_report.warnings),
                    notes=tuple(plan.notes) + tuple(validation.notes) + tuple(eval_report.improvement_notes),
                    eval_verdict=eval_report.verdict,
                    eval_score=eval_report.total_score,
                    eval_log_path=eval_report.eval_log_path,
                )
                persisted = persist_execution_outcome(self.project.root, resolved_path, workflow, success_outcome)
                self.memory_controller.record_execution_outcome(resolved_path, persisted)
                return persisted

        blockers = list(last_validation.missing_writes)
        blockers.extend(last_runtime_blockers)
        if last_eval_report:
            blockers.extend(last_eval_report.blockers)
        failed_outcome = ExecutionOutcome(
            item_id=item.identifier,
            title=item.title,
            workflow=workflow.name,
            stage=stage.name,
            agent_role=stage.agent_role,
            success=False,
            attempts_used=self.max_retries + 1,
            next_stage=stage.name,
            status="blocked",
            human_review_required=False,
            write_sections={},
            summary=(last_result.summary if last_result else "worker did not produce a usable result"),
            confidence=(last_result.confidence if last_result else None),
            assumptions=(tuple(last_result.assumptions) if last_result else tuple()),
            risks=(tuple(last_result.risks) if last_result else tuple()),
            recommended_next_action=(
                last_result.recommended_next_action
                if last_result and last_result.recommended_next_action
                else "fix the malformed output and rerun the same stage"
            ),
            warnings=(tuple(last_result.warnings) if last_result else tuple()) + (
                tuple(last_eval_report.warnings) if last_eval_report else tuple()
            ),
            blockers=tuple(blockers),
            notes=tuple(plan.notes)
            + tuple(last_validation.notes)
            + (tuple(last_eval_report.improvement_notes) if last_eval_report else tuple()),
            eval_verdict=(last_eval_report.verdict if last_eval_report else ""),
            eval_score=(last_eval_report.total_score if last_eval_report else None),
            eval_log_path=(last_eval_report.eval_log_path if last_eval_report else None),
        )
        persisted = persist_execution_outcome(self.project.root, resolved_path, workflow, failed_outcome)
        self.memory_controller.record_execution_outcome(resolved_path, persisted)
        return persisted

    def _resolve_item_path(self, item_path) -> Path:
        path = Path(item_path)
        if path.is_absolute():
            return path
        return (self.project.root / path).resolve()

    def _require_worker(self, role: str) -> BaseWorker:
        if role not in self.worker_registry:
            raise KeyError("No worker registered for role '{0}'.".format(role))
        return self.worker_registry[role]

    def _locked_sections_from_item(self, item) -> list[str]:
        raw = item.metadata.get("locked_sections", [])
        if isinstance(raw, str):
            return [raw] if raw else []
        return [str(value) for value in raw]


def parse_worker_result(raw_result) -> WorkerResult:
    """Accept a native WorkerResult or a dict-like future custom runner response."""

    if isinstance(raw_result, WorkerResult):
        return raw_result

    if isinstance(raw_result, Mapping):
        writes = raw_result.get("writes", {})
        return WorkerResult(
            writes={str(key): str(value) for key, value in writes.items()},
            summary=str(raw_result.get("summary", "")).strip(),
            confidence=float(raw_result["confidence"]) if raw_result.get("confidence") is not None else None,
            assumptions=tuple(str(value) for value in raw_result.get("assumptions", [])),
            risks=tuple(str(value) for value in raw_result.get("risks", [])),
            recommended_next_action=str(raw_result.get("recommended_next_action", "")).strip(),
            warnings=tuple(str(value) for value in raw_result.get("warnings", [])),
        )

    raise TypeError("Unsupported worker result type: {0}".format(type(raw_result).__name__))


def validate_worker_result(packet: ExecutionPacket, result: WorkerResult) -> ContractValidationResult:
    """Check the stage writes contract only, not deep creative quality."""

    missing_writes = []
    notes = []
    for section_name in packet.stage.writes_sections:
        content = result.writes.get(section_name, "")
        if not str(content).strip():
            missing_writes.append(section_name)

    if not result.summary.strip():
        notes.append("worker summary was empty")

    return ContractValidationResult(
        valid=not missing_writes,
        missing_writes=tuple(missing_writes),
        notes=tuple(notes),
    )
