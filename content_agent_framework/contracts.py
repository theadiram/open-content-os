"""Core contracts for the generic open content framework."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence


@dataclass(frozen=True)
class StageSpec:
    """One workflow stage definition."""

    name: str
    label: str
    agent_role: str
    description: str = ""
    reads_sections: Sequence[str] = field(default_factory=tuple)
    writes_sections: Sequence[str] = field(default_factory=tuple)
    required_skills: Sequence[str] = field(default_factory=tuple)
    allowed_capabilities: Sequence[str] = field(default_factory=tuple)
    next_stage: Optional[str] = None
    human_owned: bool = False
    terminal: bool = False


@dataclass(frozen=True)
class WorkflowDefinition:
    """A workflow pack that the framework can execute."""

    name: str
    description: str
    entry_stage: str
    skill_pack: str
    eval_pack: str
    stages: Mapping[str, StageSpec]
    path: Path

    def require_stage(self, stage_name: str) -> StageSpec:
        if stage_name not in self.stages:
            raise KeyError("Unknown stage '{0}' in workflow '{1}'.".format(stage_name, self.name))
        return self.stages[stage_name]

    def list_stage_names(self) -> Sequence[str]:
        return list(self.stages.keys())


@dataclass(frozen=True)
class CreatorProfile:
    """A creator identity file."""

    identifier: str
    title: str
    path: Path
    metadata: Mapping[str, object]
    sections: Mapping[str, str]


@dataclass(frozen=True)
class SkillTemplate:
    """One reusable skill template inside a skill pack."""

    identifier: str
    title: str
    path: Path
    metadata: Mapping[str, object]
    sections: Mapping[str, str]


@dataclass(frozen=True)
class SkillPack:
    """A collection of reusable stage and support skill templates."""

    name: str
    path: Path
    templates: Mapping[str, SkillTemplate]

    def require_template(self, template_id: str) -> SkillTemplate:
        if template_id not in self.templates:
            raise KeyError("Unknown skill template '{0}' in skill pack '{1}'.".format(template_id, self.name))
        return self.templates[template_id]

    def list_template_ids(self) -> Sequence[str]:
        return list(self.templates.keys())


@dataclass(frozen=True)
class EvalDimensionSpec:
    """One weighted rubric dimension inside a stage eval definition."""

    name: str
    label: str
    weight: int = 25
    keywords: Sequence[str] = field(default_factory=tuple)
    guidance: str = ""


@dataclass(frozen=True)
class StageEvalDefinition:
    """One stage-specific eval definition inside an eval pack."""

    stage_name: str
    description: str
    path: Path
    artifact_sections: Sequence[str] = field(default_factory=tuple)
    rubric_threshold: int = 70
    allow_warn_below_threshold: bool = True
    lightweight: bool = False
    dimensions: Sequence[EvalDimensionSpec] = field(default_factory=tuple)


@dataclass(frozen=True)
class EvalPack:
    """A collection of stage eval definitions."""

    name: str
    path: Path
    definitions: Mapping[str, StageEvalDefinition]

    def require_definition(self, stage_name: str) -> StageEvalDefinition:
        normalized = normalize_key(stage_name)
        if normalized not in self.definitions:
            raise KeyError("Unknown stage eval '{0}' in eval pack '{1}'.".format(stage_name, self.name))
        return self.definitions[normalized]

    def list_stage_names(self) -> Sequence[str]:
        return list(self.definitions.keys())


@dataclass(frozen=True)
class ContentItem:
    """One markdown content item tracked by the framework."""

    identifier: str
    title: str
    path: Path
    workflow: str
    creator_profile: str
    current_stage: str
    status: str
    metadata: Mapping[str, object]
    sections: Mapping[str, str]

    def missing_sections(self, section_names: Sequence[str]) -> List[str]:
        missing = []
        for section in section_names:
            if not self.sections.get(section, "").strip():
                missing.append(section)
        return missing


@dataclass(frozen=True)
class EvidenceReference:
    """A stored external-evidence reference relevant to one stage."""

    provider: str
    capability: str
    status: str
    path: Path
    fetched_at: str = ""
    summary: str = ""
    source_urls: Sequence[str] = field(default_factory=tuple)


@dataclass(frozen=True)
class ExecutionPacket:
    """Structured input passed from the coordinator to one worker."""

    item: ContentItem
    workflow: WorkflowDefinition
    stage: StageSpec
    creator_profile: CreatorProfile
    skill_pack: SkillPack
    read_sections: Mapping[str, str]
    required_skills: Mapping[str, SkillTemplate]
    attempt_number: int
    max_attempts: int
    locked_sections: Sequence[str] = field(default_factory=tuple)
    notes: Sequence[str] = field(default_factory=tuple)
    memory_notes: Sequence[str] = field(default_factory=tuple)
    allowed_capabilities: Sequence[str] = field(default_factory=tuple)
    evidence_refs: Sequence[EvidenceReference] = field(default_factory=tuple)
    toolbox: Optional[object] = None


@dataclass(frozen=True)
class WorkerResult:
    """Structured output returned by a worker."""

    writes: Mapping[str, str]
    summary: str
    confidence: Optional[float] = None
    assumptions: Sequence[str] = field(default_factory=tuple)
    risks: Sequence[str] = field(default_factory=tuple)
    recommended_next_action: str = ""
    warnings: Sequence[str] = field(default_factory=tuple)


@dataclass(frozen=True)
class ContractValidationResult:
    """Whether a worker result satisfies the stage write contract."""

    valid: bool
    missing_writes: Sequence[str] = field(default_factory=tuple)
    notes: Sequence[str] = field(default_factory=tuple)


@dataclass(frozen=True)
class InlineEvalResult:
    """Lightweight execution-time acceptance check before write-back."""

    passed: bool
    score: int
    notes: Sequence[str] = field(default_factory=tuple)
    warnings: Sequence[str] = field(default_factory=tuple)


@dataclass(frozen=True)
class EvalDimensionResult:
    """Score for one rubric dimension."""

    name: str
    label: str
    score: int
    weight: int
    notes: Sequence[str] = field(default_factory=tuple)


@dataclass(frozen=True)
class StageEvalReport:
    """Persisted result of evaluating one stage artifact."""

    item_id: str
    title: str
    workflow: str
    stage: str
    source: str
    verdict: str
    total_score: int
    rubric_threshold: int
    rubric_passed: bool
    contract_passed: bool
    policy_passed: bool
    dimension_results: Sequence[EvalDimensionResult] = field(default_factory=tuple)
    blockers: Sequence[str] = field(default_factory=tuple)
    warnings: Sequence[str] = field(default_factory=tuple)
    improvement_notes: Sequence[str] = field(default_factory=tuple)
    recommended_next_action: str = ""
    eval_log_path: Optional[Path] = None

    def should_block_for_acceptance(self, autonomous_mode: bool = False) -> bool:
        if not self.contract_passed or not self.policy_passed:
            return True
        if self.verdict == "fail":
            return True
        if autonomous_mode and not self.rubric_passed:
            return True
        return False

    def render_lines(self) -> Sequence[str]:
        lines = [
            "item_id: {0}".format(self.item_id),
            "title: {0}".format(self.title),
            "workflow: {0}".format(self.workflow),
            "stage: {0}".format(self.stage),
            "source: {0}".format(self.source),
            "verdict: {0}".format(self.verdict),
            "total_score: {0}".format(self.total_score),
            "rubric_threshold: {0}".format(self.rubric_threshold),
            "rubric_passed: {0}".format("true" if self.rubric_passed else "false"),
            "contract_passed: {0}".format("true" if self.contract_passed else "false"),
            "policy_passed: {0}".format("true" if self.policy_passed else "false"),
        ]
        if self.eval_log_path:
            lines.append("eval_log: {0}".format(self.eval_log_path))
        if self.dimension_results:
            lines.append("dimension_scores:")
            for result in self.dimension_results:
                lines.append(
                    "- {0}: {1} ({2})".format(result.name, result.score, result.weight)
                )
        if self.blockers:
            lines.append("blockers:")
            lines.extend("- {0}".format(blocker) for blocker in self.blockers)
        if self.warnings:
            lines.append("warnings:")
            lines.extend("- {0}".format(warning) for warning in self.warnings)
        if self.improvement_notes:
            lines.append("improvement_notes:")
            lines.extend("- {0}".format(note) for note in self.improvement_notes)
        if self.recommended_next_action:
            lines.append("recommended_next_action: {0}".format(self.recommended_next_action))
        return lines


@dataclass(frozen=True)
class ExecutionPlan:
    """Dry-run description of the next step for a content item."""

    item_id: str
    title: str
    workflow: str
    stage: str
    agent_role: str
    human_owned: bool
    reads_sections: Sequence[str] = field(default_factory=tuple)
    writes_sections: Sequence[str] = field(default_factory=tuple)
    required_skills: Sequence[str] = field(default_factory=tuple)
    allowed_capabilities: Sequence[str] = field(default_factory=tuple)
    next_stage: Optional[str] = None
    blockers: Sequence[str] = field(default_factory=tuple)
    notes: Sequence[str] = field(default_factory=tuple)

    @property
    def is_ready(self) -> bool:
        return not self.blockers

    def render_lines(self) -> Sequence[str]:
        lines = [
            "item_id: {0}".format(self.item_id),
            "title: {0}".format(self.title),
            "workflow: {0}".format(self.workflow),
            "stage: {0}".format(self.stage),
            "agent_role: {0}".format(self.agent_role),
            "human_owned: {0}".format("true" if self.human_owned else "false"),
        ]
        if self.reads_sections:
            lines.append("reads_sections: {0}".format(", ".join(self.reads_sections)))
        if self.writes_sections:
            lines.append("writes_sections: {0}".format(", ".join(self.writes_sections)))
        if self.required_skills:
            lines.append("required_skills: {0}".format(", ".join(self.required_skills)))
        if self.allowed_capabilities:
            lines.append("allowed_capabilities: {0}".format(", ".join(self.allowed_capabilities)))
        if self.next_stage:
            lines.append("next_stage: {0}".format(self.next_stage))
        if self.blockers:
            lines.append("blockers:")
            lines.extend("- {0}".format(blocker) for blocker in self.blockers)
        if self.notes:
            lines.append("notes:")
            lines.extend("- {0}".format(note) for note in self.notes)
        return lines


@dataclass(frozen=True)
class ExecutionOutcome:
    """Result of attempting to execute one stage for one content item."""

    item_id: str
    title: str
    workflow: str
    stage: str
    agent_role: str
    success: bool
    attempts_used: int
    next_stage: Optional[str]
    status: str
    human_review_required: bool = False
    write_sections: Mapping[str, str] = field(default_factory=dict)
    summary: str = ""
    confidence: Optional[float] = None
    assumptions: Sequence[str] = field(default_factory=tuple)
    risks: Sequence[str] = field(default_factory=tuple)
    recommended_next_action: str = ""
    warnings: Sequence[str] = field(default_factory=tuple)
    blockers: Sequence[str] = field(default_factory=tuple)
    notes: Sequence[str] = field(default_factory=tuple)
    run_log_path: Optional[Path] = None
    eval_verdict: str = ""
    eval_score: Optional[int] = None
    eval_log_path: Optional[Path] = None

    def render_lines(self) -> Sequence[str]:
        lines = [
            "item_id: {0}".format(self.item_id),
            "title: {0}".format(self.title),
            "workflow: {0}".format(self.workflow),
            "stage: {0}".format(self.stage),
            "agent_role: {0}".format(self.agent_role),
            "success: {0}".format("true" if self.success else "false"),
            "attempts_used: {0}".format(self.attempts_used),
            "status: {0}".format(self.status),
            "human_review_required: {0}".format("true" if self.human_review_required else "false"),
        ]
        if self.next_stage:
            lines.append("next_stage: {0}".format(self.next_stage))
        if self.write_sections:
            lines.append("written_sections: {0}".format(", ".join(self.write_sections.keys())))
        if self.summary:
            lines.append("summary: {0}".format(self.summary))
        if self.run_log_path:
            lines.append("run_log: {0}".format(self.run_log_path))
        if self.eval_verdict:
            lines.append("eval_verdict: {0}".format(self.eval_verdict))
        if self.eval_score is not None:
            lines.append("eval_score: {0}".format(self.eval_score))
        if self.eval_log_path:
            lines.append("eval_log: {0}".format(self.eval_log_path))
        if self.blockers:
            lines.append("blockers:")
            lines.extend("- {0}".format(blocker) for blocker in self.blockers)
        if self.notes:
            lines.append("notes:")
            lines.extend("- {0}".format(note) for note in self.notes)
        return lines


def normalize_key(value: str) -> str:
    """Normalize workflow identifiers and stage names."""

    return value.strip().lower().replace("-", "_").replace(" ", "_").replace("/", "_")


def stage_from_metadata(metadata: Mapping[str, object], fallback: str) -> str:
    """Read current stage from metadata."""

    value = metadata.get("current_stage", fallback)
    return normalize_key(str(value))


def bool_from_metadata(metadata: Mapping[str, object], key: str, default: bool = False) -> bool:
    """Read a boolean-ish metadata field."""

    value = metadata.get(key, default)
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def text_from_metadata(metadata: Mapping[str, object], key: str, default: str = "") -> str:
    """Read a metadata field as text."""

    value = metadata.get(key, default)
    return str(value).strip()
