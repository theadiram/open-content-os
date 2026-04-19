"""Default in-process workers for the generic framework."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import re
from typing import Dict, Iterable, Mapping, Optional, Sequence

from .contracts import ExecutionPacket, SkillTemplate, WorkerResult, normalize_key
from .providers import ProviderCallResult


@dataclass
class BaseWorker:
    """One in-process worker implementation."""

    role: str

    def run(self, packet: ExecutionPacket) -> WorkerResult:
        raise NotImplementedError


class SkillAwareTemplateWorker(BaseWorker):
    """Generic worker that turns skill contracts into scaffold outputs."""

    def run(self, packet: ExecutionPacket) -> WorkerResult:
        writes = {}
        assumptions = [
            "this v1 worker generates a contract-aligned scaffold rather than creator-quality final content",
            "stage-specific intelligence can later be replaced by a custom runner without changing the coordinator",
        ]
        risks = [
            "artifact quality still depends on a future richer worker implementation",
            "inline eval currently checks execution readiness, not full creative quality",
        ]

        for section_name in packet.stage.writes_sections:
            template = select_template_for_section(section_name, packet.required_skills)
            writes[section_name] = render_section_output(section_name, template, packet)

        recommended_next_action = "review the generated scaffold, then continue to {0}".format(
            packet.stage.next_stage or "the next human or terminal step"
        )
        return WorkerResult(
            writes=writes,
            summary="generated {0} section(s) for stage '{1}' using worker '{2}'".format(
                len(writes), packet.stage.name, self.role
            ),
            confidence=0.46,
            assumptions=tuple(assumptions),
            risks=tuple(risks),
            recommended_next_action=recommended_next_action,
            warnings=("generic scaffold output; replace with a custom worker for production quality",),
        )


class ResearchIdeationWorker(SkillAwareTemplateWorker):
    def __init__(self) -> None:
        super().__init__(role="research_ideation_agent")

    def run(self, packet: ExecutionPacket) -> WorkerResult:
        raw_idea = packet.read_sections.get("Raw Idea", "").strip()
        queries = build_research_queries(raw_idea)
        research_data = collect_research_inputs(packet, raw_idea, queries)

        writes = {
            "Research": render_research_findings(packet, raw_idea, queries, research_data),
            "Idea Generation": render_idea_candidates(packet, raw_idea, research_data),
        }
        assumptions = [
            "the first live worker should gather evidence, but still degrade safely when providers are missing",
            "research is strongest when YouTube search, video details, and comments are available together",
        ]
        risks = list(research_data["risks"])
        if not research_data["has_mandatory_live_research"]:
            risks.append("mandatory live research signals were incomplete, so candidate strength is partly heuristic")

        confidence = 0.72 if research_data["has_mandatory_live_research"] else 0.41
        recommended_next_action = (
            "validate the top 3 candidate ideas against proof path, brand fit, and execution realism"
        )
        warnings = tuple(research_data["warnings"])
        summary = (
            "researched {0} outlier video(s), {1} adjacent channel(s), and generated {2} candidate idea(s)".format(
                len(research_data["top_videos"]),
                len(research_data["adjacent_channels"]),
                len(research_data["candidate_ideas"]),
            )
        )
        return WorkerResult(
            writes=writes,
            summary=summary,
            confidence=confidence,
            assumptions=tuple(assumptions),
            risks=tuple(risks),
            recommended_next_action=recommended_next_action,
            warnings=warnings,
        )


class ValidationWorker(SkillAwareTemplateWorker):
    def __init__(self) -> None:
        super().__init__(role="validation_agent")

    def run(self, packet: ExecutionPacket) -> WorkerResult:
        idea_generation = packet.read_sections.get("Idea Generation", "").strip()
        candidates = parse_candidate_ideas(idea_generation)
        evaluation = evaluate_candidate_set(candidates)

        writes = {
            "Validation": render_validation_output(packet, candidates, evaluation),
        }
        summary = "validated {0} candidate idea(s); decision: {1}".format(
            len(candidates),
            evaluation["decision"],
        )
        recommended_next_action = str(evaluation["next_action"])
        warnings = tuple(evaluation["warnings"])
        risks = tuple(evaluation["risks"])
        return WorkerResult(
            writes=writes,
            summary=summary,
            confidence=float(evaluation["confidence"]),
            assumptions=(
                "generic validation should act as a real gate without assuming one creator's taste",
                "top candidate selection should prefer proof strength and execution realism over abstract cleverness",
            ),
            risks=risks,
            recommended_next_action=recommended_next_action,
            warnings=warnings,
        )


class PackagingWorker(SkillAwareTemplateWorker):
    def __init__(self) -> None:
        super().__init__(role="packaging_agent")

    def run(self, packet: ExecutionPacket) -> WorkerResult:
        validation_text = packet.read_sections.get("Validation", "").strip()
        packaging_context = parse_validation_context(validation_text)
        packaging_directions = build_packaging_directions(packaging_context, count=9)
        writes = {
            "Title Thumbnail Directions": render_packaging_output(packet, packaging_context, packaging_directions),
        }
        return WorkerResult(
            writes=writes,
            summary="generated {0} ranked title-thumbnail directions".format(len(packaging_directions)),
            confidence=0.66 if packaging_context["decision"] == "pass" else 0.54,
            assumptions=(
                "generic packaging should create meaningful variation before micro-optimizing wording",
                "title and thumbnail should be evaluated as one system, not separate assets",
            ),
            risks=(
                "without creator-specific taste calibration, some directions may feel broader than the eventual channel fit",
                "packaging still depends on the underlying validation quality and proof path clarity",
            ),
            recommended_next_action="select the top 3 pairs, choose one primary direction, and move into draft direction",
            warnings=tuple(packaging_context["warnings"]),
        )


class DraftDirectionWorker(SkillAwareTemplateWorker):
    def __init__(self) -> None:
        super().__init__(role="draft_direction_agent")

    def run(self, packet: ExecutionPacket) -> WorkerResult:
        packaging_text = packet.read_sections.get("Title Thumbnail Directions", "").strip()
        packaging_choice = parse_packaging_context(packaging_text)
        draft_plan = build_draft_direction_plan(packaging_choice)
        writes = {
            "Draft Direction": render_draft_direction_output(packet, packaging_choice, draft_plan),
        }
        return WorkerResult(
            writes=writes,
            summary="created draft direction plan for packaging pair '{0}'".format(packaging_choice["title"]),
            confidence=0.64,
            assumptions=(
                "generic draft direction should guide writing strongly without replacing the creator's final voice",
                "the first minute must confirm the package promise before explanation expands",
            ),
            risks=(
                "without a creator-specific voice pack, hooks should stay strong but not overly stylized",
                "if the chosen package is weak, even a good draft plan will inherit that weakness",
            ),
            recommended_next_action="write the real script using the recommended hook, outline, and proof plan",
            warnings=tuple(packaging_choice["warnings"]),
        )


class FinalProductionWorker(SkillAwareTemplateWorker):
    def __init__(self) -> None:
        super().__init__(role="final_production_agent")

    def run(self, packet: ExecutionPacket) -> WorkerResult:
        human_draft = packet.read_sections.get("Human Draft", "").strip()
        production_context = analyze_human_draft(human_draft)
        writes = {
            "Final Production": render_final_production_output(packet, production_context),
        }
        return WorkerResult(
            writes=writes,
            summary="produced a final polish and production handoff across {0} section(s)".format(
                len(production_context["sections"])
            ),
            confidence=0.62,
            assumptions=(
                "generic final production should preserve the creator's script unless the leverage of a change is clear",
                "production notes should help a real editor or solo creator execute quickly",
            ),
            risks=(
                "without creator-specific production taste, notes should stay practical rather than overly stylized",
                "if the human draft is very rough, final production will surface bigger structure concerns rather than hide them",
            ),
            recommended_next_action="review the polish table, keep strong original lines, then approve for shoot or request revision",
            warnings=tuple(production_context["warnings"]),
        )


DEFAULT_WORKER_REGISTRY: Mapping[str, BaseWorker] = {
    "research_ideation_agent": ResearchIdeationWorker(),
    "validation_agent": ValidationWorker(),
    "packaging_agent": PackagingWorker(),
    "draft_direction_agent": DraftDirectionWorker(),
    "final_production_agent": FinalProductionWorker(),
}


def select_template_for_section(
    section_name: str, required_skills: Mapping[str, SkillTemplate]
) -> Optional[SkillTemplate]:
    """Try to map a write section back to the skill template that defines it."""

    normalized_section = normalize_key(section_name)
    if normalized_section in required_skills:
        return required_skills[normalized_section]

    for skill_id, template in required_skills.items():
        if skill_id == "brand_context":
            continue
        if skill_id in normalized_section or normalized_section in skill_id:
            return template

    ordered_templates = [template for skill_id, template in required_skills.items() if skill_id != "brand_context"]
    if ordered_templates:
        return ordered_templates[-1]
    return None


def render_section_output(section_name: str, template: Optional[SkillTemplate], packet: ExecutionPacket) -> str:
    """Render one section scaffold using the stage packet and matched skill."""

    output_fields = extract_numbered_items(template.sections.get("Output Contract", "") if template else "")
    input_fields = extract_bullets(template.sections.get("Inputs", "") if template else "")
    read_summaries = summarize_read_sections(packet.read_sections)

    lines = [
        "_Generated by `{0}` on attempt {1}/{2}._".format(
            packet.stage.agent_role,
            packet.attempt_number,
            packet.max_attempts,
        ),
        "",
        "**Stage Context**",
        "- item: {0}".format(packet.item.title),
        "- stage: {0}".format(packet.stage.label),
        "- creator profile: {0}".format(packet.creator_profile.title),
        "- skill template: {0}".format(template.title if template else "fallback generic contract"),
    ]

    if input_fields:
        lines.extend(["", "**Expected Inputs**"])
        lines.extend("- {0}".format(item) for item in input_fields)

    if read_summaries:
        lines.extend(["", "**Input Snapshot**"])
        for heading, summary in read_summaries.items():
            lines.append("- {0}: {1}".format(heading, summary))
            lines.append("")

    if packet.memory_notes:
        lines.extend(["**Relevant Memory**", ""])
        lines.extend("- {0}".format(note) for note in packet.memory_notes)
        lines.append("")

    if packet.allowed_capabilities:
        lines.extend(["**Allowed Capabilities**", ""])
        lines.extend("- {0}".format(capability) for capability in packet.allowed_capabilities)
        lines.append("")

    if packet.evidence_refs:
        lines.extend(["**Existing Evidence**", ""])
        for reference in packet.evidence_refs:
            lines.append(
                "- [{0}] {1}: {2}".format(
                    reference.status,
                    reference.capability,
                    reference.summary or str(reference.path),
                )
            )
        lines.append("")

    if output_fields:
        lines.extend(["**Required Output Scaffold**", ""])
        for field in output_fields:
            lines.append("- {0}".format(field))
            lines.append("  - Status: pending refinement")
            lines.append("  - Source: {0}".format(packet.stage.agent_role))
            lines.append("  - Notes: replace this scaffold with creator- or model-generated content.")
            lines.append("")
    else:
        lines.extend(
            [
                "",
                "**Output Scaffold**",
                "- This section was generated without a detailed output contract in the matched skill.",
                "- Replace this placeholder with the real stage artifact.",
                "",
            ]
        )

    lines.extend(
        [
            "**Coordinator Handoff**",
            "- target section: {0}".format(section_name),
            "- next stage: {0}".format(packet.stage.next_stage or "terminal"),
            "- locked sections visible: {0}".format(", ".join(packet.locked_sections) if packet.locked_sections else "none"),
            "- allowed capabilities: {0}".format(
                ", ".join(packet.allowed_capabilities) if packet.allowed_capabilities else "none"
            ),
        ]
    )
    return "\n".join(lines).strip()


def collect_research_inputs(
    packet: ExecutionPacket,
    raw_idea: str,
    queries: Sequence[Mapping[str, str]],
) -> Mapping[str, object]:
    """Run provider-backed research for the ideation stage when available."""

    search_results = []
    warnings = []
    risks = []
    used_capabilities = []

    for query in queries:
        result = maybe_invoke(packet, "youtube.search_videos", {"query": query["query"], "max_results": 3})
        if result:
            used_capabilities.append("youtube.search_videos")
            if result.ok:
                search_results.extend(result.output_payload.get("items", []))
            else:
                warnings.append("youtube search failed for '{0}': {1}".format(query["label"], result.error_message))

    deduped_videos = dedupe_videos(search_results)[:12]
    detailed_videos = list(deduped_videos)
    if deduped_videos:
        details_result = maybe_invoke(
            packet,
            "youtube.get_videos",
            {"video_ids": [video.get("video_id", "") for video in deduped_videos if video.get("video_id")]},
        )
        if details_result:
            used_capabilities.append("youtube.get_videos")
            if details_result.ok and details_result.output_payload.get("videos"):
                detailed_videos = dedupe_videos(details_result.output_payload.get("videos", []))[:12]
            elif not details_result.ok:
                warnings.append("video detail lookup failed: {0}".format(details_result.error_message))

    top_videos = rank_videos_for_research(detailed_videos)[:12]
    adjacent_channels = collect_adjacent_channels(packet, top_videos, warnings, used_capabilities)
    comments = collect_comments(packet, top_videos, warnings, used_capabilities)
    transcripts = collect_transcripts(packet, top_videos, warnings, used_capabilities)
    web_context = collect_web_context(packet, raw_idea, warnings, used_capabilities)

    title_patterns = summarize_title_patterns(top_videos)
    comment_themes = summarize_text_themes([entry.get("text", "") for entry in comments], limit=5)
    transcript_themes = summarize_text_themes([entry.get("full_text", "") for entry in transcripts], limit=5)
    hold_notes, remix_notes = derive_hold_and_remix(title_patterns, comment_themes, top_videos)
    risk_notes = derive_research_risks(top_videos, comments, transcripts, adjacent_channels)
    risks.extend(risk_notes)

    candidate_ideas = generate_candidate_ideas(
        raw_idea=raw_idea,
        top_videos=top_videos,
        comment_themes=comment_themes,
        hold_notes=hold_notes,
        remix_notes=remix_notes,
        limit=4,
    )
    has_mandatory_live_research = bool(top_videos) and bool(comments)
    if not top_videos:
        warnings.append("no live YouTube outlier videos were available; research output is fallback-heavy")
    if not comments:
        warnings.append("no usable YouTube comments were available; audience-desire signals are weaker")
    if not transcripts:
        warnings.append("no transcripts were available; narrative structure inference is weaker")

    return {
        "top_videos": top_videos,
        "adjacent_channels": adjacent_channels,
        "comments": comments,
        "transcripts": transcripts,
        "web_context": web_context,
        "title_patterns": title_patterns,
        "comment_themes": comment_themes,
        "transcript_themes": transcript_themes,
        "hold_notes": hold_notes,
        "remix_notes": remix_notes,
        "risks": tuple(risks),
        "warnings": tuple(deduplicate_strings(warnings)),
        "candidate_ideas": candidate_ideas,
        "has_mandatory_live_research": has_mandatory_live_research,
        "used_capabilities": tuple(deduplicate_strings(used_capabilities)),
    }


def maybe_invoke(
    packet: ExecutionPacket,
    capability_name: str,
    payload: Mapping[str, object],
) -> Optional[ProviderCallResult]:
    """Call a capability if the toolbox exists and the stage is allowed to use it."""

    if not packet.toolbox or capability_name not in packet.allowed_capabilities:
        return None
    return packet.toolbox.invoke(capability_name, payload)


def build_research_queries(raw_idea: str) -> Sequence[Mapping[str, str]]:
    """Create a small multi-angle research plan from the raw idea."""

    topic = extract_topic_phrase(raw_idea)
    return (
        {"label": "direct", "query": raw_idea.strip() or topic},
        {"label": "adjacent", "query": "{0} case study".format(topic)},
        {"label": "contrarian", "query": "why {0} fails".format(topic)},
        {"label": "audience_desire", "query": "{0} experiment builder documentary".format(topic)},
    )


def extract_topic_phrase(raw_idea: str, limit: int = 6) -> str:
    """Reduce a raw idea into a concise query phrase."""

    tokens = re.findall(r"[A-Za-z0-9']+", raw_idea.lower())
    stopwords = {
        "a",
        "an",
        "and",
        "another",
        "as",
        "be",
        "build",
        "can",
        "creator",
        "did",
        "does",
        "for",
        "from",
        "how",
        "if",
        "instead",
        "into",
        "is",
        "it",
        "of",
        "on",
        "one",
        "or",
        "real",
        "that",
        "the",
        "this",
        "to",
        "turn",
        "what",
        "working",
    }
    filtered = []
    for token in tokens:
        if token in stopwords or token.isdigit():
            continue
        if token not in filtered:
            filtered.append(token)
    if not filtered:
        return "systems problem solving"
    return " ".join(filtered[:limit])


def dedupe_videos(videos: Sequence[Mapping[str, object]]) -> list[Mapping[str, object]]:
    """Deduplicate normalized videos by video id."""

    seen = {}
    for video in videos:
        video_id = str(video.get("video_id", "")).strip()
        if not video_id:
            continue
        seen[video_id] = video
    return list(seen.values())


def rank_videos_for_research(videos: Sequence[Mapping[str, object]]) -> list[Mapping[str, object]]:
    """Prefer higher-view, clearer-title videos first."""

    return sorted(
        videos,
        key=lambda video: (
            int(video.get("view_count") or 0),
            len(str(video.get("title", "")).strip()),
        ),
        reverse=True,
    )


def collect_adjacent_channels(
    packet: ExecutionPacket,
    top_videos: Sequence[Mapping[str, object]],
    warnings: list[str],
    used_capabilities: list[str],
) -> Sequence[Mapping[str, object]]:
    """Fetch recent uploads from the strongest adjacent channels."""

    channel_scores = {}
    channel_names = {}
    for video in top_videos:
        channel_id = str(video.get("channel_id", "")).strip()
        if not channel_id:
            continue
        channel_scores[channel_id] = channel_scores.get(channel_id, 0) + int(video.get("view_count") or 0)
        if video.get("channel_name"):
            channel_names[channel_id] = str(video.get("channel_name"))

    ordered_channels = [
        channel_id
        for channel_id, _score in sorted(channel_scores.items(), key=lambda item: item[1], reverse=True)[:4]
    ]
    adjacent = []
    for channel_id in ordered_channels:
        result = maybe_invoke(
            packet,
            "youtube.get_channel_uploads",
            {"channel_id": channel_id, "max_results": 3},
        )
        if result:
            used_capabilities.append("youtube.get_channel_uploads")
            if result.ok:
                adjacent.append(
                    {
                        "channel_id": channel_id,
                        "channel_name": channel_names.get(channel_id, channel_id),
                        "videos": result.output_payload.get("videos", []),
                    }
                )
            else:
                warnings.append(
                    "adjacent channel lookup failed for {0}: {1}".format(
                        channel_names.get(channel_id, channel_id),
                        result.error_message,
                    )
                )
    return adjacent


def collect_comments(
    packet: ExecutionPacket,
    top_videos: Sequence[Mapping[str, object]],
    warnings: list[str],
    used_capabilities: list[str],
) -> Sequence[Mapping[str, object]]:
    """Fetch high-signal comments from a few top outliers."""

    collected = []
    for video in top_videos[:3]:
        result = maybe_invoke(
            packet,
            "youtube.get_comments",
            {"video_id": video.get("video_id", ""), "max_results": 5, "order": "relevance"},
        )
        if result:
            used_capabilities.append("youtube.get_comments")
            if result.ok:
                for comment in result.output_payload.get("comments", []):
                    enriched = dict(comment)
                    enriched["video_title"] = video.get("title", "")
                    collected.append(enriched)
            else:
                warnings.append(
                    "comment lookup failed for '{0}': {1}".format(video.get("title", ""), result.error_message)
                )
    return collected


def collect_transcripts(
    packet: ExecutionPacket,
    top_videos: Sequence[Mapping[str, object]],
    warnings: list[str],
    used_capabilities: list[str],
) -> Sequence[Mapping[str, object]]:
    """Fetch optional transcripts from top videos when available."""

    collected = []
    for video in top_videos[:2]:
        result = maybe_invoke(
            packet,
            "transcript.get_video_transcript",
            {"video_id": video.get("video_id", ""), "url": video.get("url", "")},
        )
        if result:
            used_capabilities.append("transcript.get_video_transcript")
            if result.ok:
                transcript = dict(result.output_payload.get("transcript", {}))
                transcript["video_title"] = video.get("title", "")
                collected.append(transcript)
            else:
                warnings.append(
                    "transcript lookup failed for '{0}': {1}".format(video.get("title", ""), result.error_message)
                )
    return collected


def collect_web_context(
    packet: ExecutionPacket,
    raw_idea: str,
    warnings: list[str],
    used_capabilities: list[str],
) -> Sequence[Mapping[str, object]]:
    """Fetch optional non-YouTube context for the raw idea."""

    result = maybe_invoke(packet, "web_search.search", {"query": extract_topic_phrase(raw_idea), "max_results": 3})
    if not result:
        return tuple()
    used_capabilities.append("web_search.search")
    if not result.ok:
        warnings.append("web search context failed: {0}".format(result.error_message))
        return tuple()
    items = result.output_payload.get("items", [])
    return tuple(items if isinstance(items, list) else [])


def summarize_title_patterns(videos: Sequence[Mapping[str, object]]) -> Mapping[str, int]:
    """Summarize simple packaging patterns from outlier titles."""

    counter = Counter()
    for video in videos:
        title = str(video.get("title", "")).strip()
        lowered = title.lower()
        if title:
            counter["total_titles"] += 1
        if title.startswith("I ") or title.startswith("We "):
            counter["first_person"] += 1
        if "?" in title:
            counter["question"] += 1
        if any(char.isdigit() for char in title):
            counter["numbers"] += 1
        if lowered.startswith("how ") or lowered.startswith("how to "):
            counter["how_to"] += 1
        if any(word in lowered for word in ("built", "tried", "fixed", "spent")):
            counter["proof_verbs"] += 1
    return dict(counter)


def summarize_text_themes(texts: Sequence[str], limit: int = 5) -> Sequence[str]:
    """Extract a few repeated non-trivial terms from comments or transcripts."""

    stopwords = {
        "about",
        "after",
        "again",
        "also",
        "because",
        "been",
        "being",
        "build",
        "built",
        "could",
        "from",
        "have",
        "into",
        "just",
        "more",
        "much",
        "only",
        "that",
        "their",
        "them",
        "there",
        "they",
        "this",
        "what",
        "with",
        "would",
        "your",
    }
    counter = Counter()
    for text in texts:
        for token in re.findall(r"[A-Za-z0-9']+", text.lower()):
            if len(token) < 4 or token in stopwords or token.isdigit():
                continue
            counter[token] += 1
    return [word for word, _count in counter.most_common(limit)]


def derive_hold_and_remix(
    title_patterns: Mapping[str, int],
    comment_themes: Sequence[str],
    top_videos: Sequence[Mapping[str, object]],
) -> tuple[Sequence[str], Sequence[str]]:
    """Convert observed patterns into hold vs remix notes."""

    hold_notes = []
    remix_notes = []
    total_titles = int(title_patterns.get("total_titles", 0) or 0)
    if total_titles:
        if int(title_patterns.get("first_person", 0) or 0) >= max(1, total_titles // 3):
            hold_notes.append("first-person proof framing appears repeatedly in the strongest outliers")
        if int(title_patterns.get("proof_verbs", 0) or 0) >= max(1, total_titles // 4):
            hold_notes.append("proof verbs like built, tried, or fixed help the click promise feel earned")
        if int(title_patterns.get("numbers", 0) or 0) >= max(1, total_titles // 4):
            remix_notes.append("numeric specificity works, but should be tied to real proof rather than vanity metrics")
        if int(title_patterns.get("how_to", 0) or 0) >= max(1, total_titles // 3):
            remix_notes.append("tutorial-style phrasing is present, but a builder-proof angle may feel more differentiated")
    if comment_themes:
        hold_notes.append("comments suggest recurring audience interest around: {0}".format(", ".join(comment_themes[:3])))
    if top_videos:
        remix_notes.append(
            "avoid copying any one title format directly; remix the pattern with the creator's own proof world"
        )
    return tuple(hold_notes or ["hold clear proof and strong audience desire signals"]), tuple(
        remix_notes or ["remix surface packaging so the idea stays original"]
    )


def derive_research_risks(
    top_videos: Sequence[Mapping[str, object]],
    comments: Sequence[Mapping[str, object]],
    transcripts: Sequence[Mapping[str, object]],
    adjacent_channels: Sequence[Mapping[str, object]],
) -> Sequence[str]:
    """Infer a few research-side risks to carry forward."""

    risks = []
    if len(top_videos) < 5:
        risks.append("outlier sample is still shallow, so pattern confidence is limited")
    if not comments:
        risks.append("no strong comment sample means weaker audience-desire inference")
    if not transcripts:
        risks.append("without transcripts, structural insight comes more from packaging than narrative payoff")
    if len(adjacent_channels) < 2:
        risks.append("adjacent-channel map is thin, so remix opportunities may be incomplete")
    return tuple(risks)


def generate_candidate_ideas(
    raw_idea: str,
    top_videos: Sequence[Mapping[str, object]],
    comment_themes: Sequence[str],
    hold_notes: Sequence[str],
    remix_notes: Sequence[str],
    limit: int = 4,
) -> Sequence[Mapping[str, object]]:
    """Generate ranked candidate ideas from research signals."""

    topic = extract_topic_phrase(raw_idea, limit=5)
    references = [str(video.get("title", "")).strip() for video in top_videos[:3] if video.get("title")]
    audience_signal = ", ".join(comment_themes[:3]) if comment_themes else "proof, tension, and useful insight"
    candidates = [
        {
            "angle_label": "proof_first_experiment",
            "short_concept_summary": (
                "Document a real attempt to solve `{0}` and show what the build process proves in practice.".format(
                    topic
                )
            ),
            "why_it_matters": "It turns a vague problem into evidence-backed builder learning.",
            "why_it_fits_creator": "This keeps the creator inside the work instead of outside commenting on it.",
            "tension_or_curiosity": "Can visible proof beat generic tutorial content in this problem world?",
            "proof_promise": "The video should show research signals, failed attempts, and a working response.",
            "best_fit_references": references,
            "biggest_risk": "If the build proof is weak, the video can feel like framing without payoff.",
        },
        {
            "angle_label": "broken_system_breakdown",
            "short_concept_summary": (
                "Use `{0}` as one example of a broader broken-system pattern, then show the first practical fix.".format(
                    topic
                )
            ),
            "why_it_matters": "It gives the audience a universal lesson, not just a niche industry update.",
            "why_it_fits_creator": "The creator's brand is strongest when specific proof becomes a general builder lesson.",
            "tension_or_curiosity": "Most people assume the obvious bottleneck is the real problem. What if it is not?",
            "proof_promise": "Research, examples, and one tangible intervention must reveal the real bottleneck.",
            "best_fit_references": references,
            "biggest_risk": "Could become too abstract if the concrete problem world is not visual enough.",
        },
        {
            "angle_label": "challenge_with_constraints",
            "short_concept_summary": (
                "Frame `{0}` as a constraint-heavy challenge with visible tradeoffs, then test a solution under pressure.".format(
                    topic
                )
            ),
            "why_it_matters": "Constraint-heavy builds create tension and make the outcome easier to care about.",
            "why_it_fits_creator": "The creator's audience relates to real limits more than polished certainty.",
            "tension_or_curiosity": "What happens when you try to solve this with limited time, money, or proof?",
            "proof_promise": "The audience should see the constraint, the attempt, and what actually worked or failed.",
            "best_fit_references": references,
            "biggest_risk": "Could feel gimmicky if the challenge framing overwhelms the real lesson.",
        },
        {
            "angle_label": "audience_desire_bridge",
            "short_concept_summary": (
                "Bridge `{0}` to the audience's deeper desire for `{1}`, then use one build as the proof world.".format(
                    topic,
                    audience_signal,
                )
            ),
            "why_it_matters": "This angle helps the industry context feel relevant to builders outside that industry.",
            "why_it_fits_creator": "It protects the brand from becoming a niche-only channel.",
            "tension_or_curiosity": "Why does this specific problem reveal a bigger lesson for ambitious builders?",
            "proof_promise": "The video must show how the problem teaches something transferable and real.",
            "best_fit_references": references,
            "biggest_risk": "If the bridge is too broad, the video may lose the sharpness of the original problem.",
        },
    ]
    for candidate in candidates:
        candidate["hold_vs_remix"] = {
            "hold": hold_notes[:2],
            "remix": remix_notes[:2],
        }
    return tuple(candidates[:limit])


def render_research_findings(
    packet: ExecutionPacket,
    raw_idea: str,
    queries: Sequence[Mapping[str, str]],
    research_data: Mapping[str, object],
) -> str:
    """Render a real research artifact for the ideation stage."""

    lines = [
        "_Generated by `research_ideation_agent` on attempt {0}/{1}._".format(
            packet.attempt_number,
            packet.max_attempts,
        ),
        "",
        "**Research Brief**",
        "- raw idea: {0}".format(raw_idea or "_missing raw idea_"),
        "- stage goal: find outlier references, adjacent channels, audience signals, and remixable patterns",
        "- mandatory live evidence satisfied: {0}".format(
            "yes" if research_data["has_mandatory_live_research"] else "no"
        ),
        "",
    ]
    if packet.allowed_capabilities:
        lines.extend(["**Allowed Capabilities**"])
        lines.extend("- {0}".format(capability) for capability in packet.allowed_capabilities)
        lines.append("")

    lines.extend(
        [
        "**Search Plan**",
        ]
    )
    for query in queries:
        lines.append("- {0}: {1}".format(query["label"], query["query"]))

    lines.extend(["", "**Top Outlier Videos**"])
    top_videos = research_data["top_videos"]
    if top_videos:
        for index, video in enumerate(top_videos[:8], start=1):
            lines.append(
                "{0}. {1} | channel: {2} | views: {3} | duration: {4}".format(
                    index,
                    video.get("title", "Untitled"),
                    video.get("channel_name", "unknown"),
                    video.get("view_count", "n/a"),
                    video.get("duration", "n/a"),
                )
            )
            if video.get("url"):
                lines.append("   - url: {0}".format(video["url"]))
    else:
        lines.append("- No live outlier videos were collected. Configure YouTube provider access for full research.")

    lines.extend(["", "**Adjacent Channels**"])
    adjacent_channels = research_data["adjacent_channels"]
    if adjacent_channels:
        for entry in adjacent_channels[:4]:
            titles = [video.get("title", "") for video in entry.get("videos", [])[:3] if video.get("title")]
            lines.append(
                "- {0}: recent uploads -> {1}".format(
                    entry.get("channel_name", entry.get("channel_id", "unknown")),
                    "; ".join(titles) if titles else "no normalized uploads",
                )
            )
    else:
        lines.append("- Adjacent-channel exploration was not available or did not return usable uploads.")

    lines.extend(["", "**Audience Signals From Comments**"])
    comments = research_data["comments"]
    if comments:
        for comment in comments[:5]:
            lines.append(
                "- [{0}] {1}".format(
                    comment.get("video_title", "unknown video"),
                    comment.get("text", "").strip()[:220],
                )
            )
    else:
        lines.append("- No high-signal comments were available.")

    lines.extend(["", "**Transcript / Narrative Signals**"])
    transcripts = research_data["transcripts"]
    if transcripts:
        lines.append(
            "- repeated transcript themes: {0}".format(
                ", ".join(research_data["transcript_themes"]) if research_data["transcript_themes"] else "none extracted"
            )
        )
        for transcript in transcripts[:2]:
            lines.append("- {0}".format(transcript.get("video_title", "unknown video")))
    else:
        lines.append("- No transcripts were available.")

    lines.extend(
        [
            "",
            "**Useful Outlier Patterns**",
            "- title patterns: {0}".format(render_pattern_summary(research_data["title_patterns"])),
            "- audience themes: {0}".format(
                ", ".join(research_data["comment_themes"]) if research_data["comment_themes"] else "not enough comment data"
            ),
        ]
    )

    lines.extend(["", "**Hold vs Remix**"])
    lines.extend("- hold: {0}".format(note) for note in research_data["hold_notes"])
    lines.extend("- remix: {0}".format(note) for note in research_data["remix_notes"])

    lines.extend(["", "**Research Risks**"])
    lines.extend("- {0}".format(note) for note in research_data["risks"])

    if research_data["warnings"]:
        lines.extend(["", "**Warnings**"])
        lines.extend("- {0}".format(note) for note in research_data["warnings"])

    if research_data["used_capabilities"]:
        lines.extend(["", "**Capabilities Used**"])
        lines.extend("- {0}".format(capability) for capability in research_data["used_capabilities"])

    return "\n".join(lines).strip()


def render_idea_candidates(
    packet: ExecutionPacket,
    raw_idea: str,
    research_data: Mapping[str, object],
) -> str:
    """Render ranked candidate long-form ideas from the research pass."""

    lines = [
        "_Generated by `research_ideation_agent` on attempt {0}/{1}._".format(
            packet.attempt_number,
            packet.max_attempts,
        ),
        "",
        "**Candidate Idea Set**",
        "- source raw idea: {0}".format(raw_idea or "_missing raw idea_"),
        "- candidate count: {0}".format(len(research_data["candidate_ideas"])),
        "- evidence quality: {0}".format(
            "live research-backed" if research_data["has_mandatory_live_research"] else "fallback / partial live evidence"
        ),
        "",
    ]

    for index, candidate in enumerate(research_data["candidate_ideas"], start=1):
        lines.extend(
            [
                "{0}. **{1}**".format(index, candidate["angle_label"]),
                "- short concept summary: {0}".format(candidate["short_concept_summary"]),
                "- why it matters: {0}".format(candidate["why_it_matters"]),
                "- why it fits the creator: {0}".format(candidate["why_it_fits_creator"]),
                "- tension or curiosity: {0}".format(candidate["tension_or_curiosity"]),
                "- proof promise: {0}".format(candidate["proof_promise"]),
                "- best-fit references: {0}".format(
                    "; ".join(candidate["best_fit_references"]) if candidate["best_fit_references"] else "none"
                ),
                "- hold vs remix: hold -> {0} | remix -> {1}".format(
                    "; ".join(candidate["hold_vs_remix"]["hold"]),
                    "; ".join(candidate["hold_vs_remix"]["remix"]),
                ),
                "- biggest risk: {0}".format(candidate["biggest_risk"]),
                "",
            ]
        )

    lines.extend(
        [
            "**Recommendation**",
            "- primary candidate: {0}".format(
                research_data["candidate_ideas"][0]["angle_label"] if research_data["candidate_ideas"] else "none"
            ),
            "- next step: move the top 3 candidates into validation and pressure-test proof strength",
        ]
    )
    return "\n".join(lines).strip()


def parse_candidate_ideas(text: str) -> Sequence[Mapping[str, object]]:
    """Parse the ideation worker's ranked candidate block into structured candidates."""

    candidates = []
    current = None
    pattern = re.compile(r"^\d+\.\s+\*\*(.+?)\*\*$")
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = pattern.match(line)
        if match:
            if current:
                candidates.append(current)
            current = {"angle_label": match.group(1).strip()}
            continue
        if current and line.startswith("- ") and ": " in line:
            key, value = line[2:].split(": ", 1)
            current[normalize_key(key)] = value.strip()
    if current:
        candidates.append(current)

    if candidates:
        return tuple(candidates)

    collapsed = " ".join(text.split())
    if not collapsed:
        return tuple()
    return (
        {
            "angle_label": "fallback_candidate",
            "short_concept_summary": collapsed[:240],
            "why_it_matters": "The ideation artifact should be reworked into structured candidate ideas.",
            "why_it_fits_the_creator": "No structured candidate parsing was available, so this is a fallback.",
            "tension_or_curiosity": "Unclear because the idea-generation stage did not produce a parseable candidate set.",
            "proof_promise": "Unknown until ideation output is improved.",
            "best_fit_references": "none",
            "biggest_risk": "validation is working from fallback input rather than clear ideation artifacts.",
        },
    )


def evaluate_candidate_set(candidates: Sequence[Mapping[str, object]]) -> Mapping[str, object]:
    """Score idea candidates and choose a validation decision."""

    if not candidates:
        return {
            "decision": "fail",
            "confidence": 0.34,
            "total_score": 22,
            "selected_candidate": {},
            "dimension_scores": {},
            "top_reasons": ("no parseable candidate ideas were available",),
            "strongest_reason_to_make": "none yet",
            "strongest_reason_not": "the ideation output is too incomplete to validate",
            "next_action": "return to ideation and generate 3-5 structured candidates first",
            "warnings": ("validation is running on empty ideation input",),
            "risks": ("validation cannot meaningfully pass without structured candidates",),
        }

    ranked = []
    for candidate in candidates:
        dimension_scores = score_candidate(candidate)
        total = round(sum(dimension_scores.values()) / max(len(dimension_scores), 1))
        ranked.append(
            {
                "candidate": candidate,
                "dimension_scores": dimension_scores,
                "total_score": total,
            }
        )
    ranked.sort(key=lambda entry: entry["total_score"], reverse=True)
    best = ranked[0]
    total_score = best["total_score"]
    decision = "pass" if total_score >= 74 else "hold" if total_score >= 60 else "fail"
    dimension_scores = best["dimension_scores"]
    strongest_dimensions = sorted(dimension_scores.items(), key=lambda item: item[1], reverse=True)[:3]
    top_reasons = tuple(
        "{0} scored {1}/100".format(label.replace("_", " "), score) for label, score in strongest_dimensions
    )
    strongest_reason_to_make = derive_make_reason(best["candidate"], dimension_scores)
    strongest_reason_not = str(best["candidate"].get("biggest_risk", "the proof path is still weak")).strip()
    next_action = (
        "move the top candidate into packaging and test 9 title-thumbnail systems"
        if decision == "pass"
        else "tighten the angle, strengthen the proof promise, and revalidate"
        if decision == "hold"
        else "return to ideation, narrow the concept, and build stronger proof before continuing"
    )
    warnings = []
    if len(candidates) < 3:
        warnings.append("fewer than 3 candidate ideas were available, so comparison quality is lower")
    if "none" in str(best["candidate"].get("best_fit_references", "")).lower():
        warnings.append("best-fit references are weak or missing, so originality is easier to preserve but harder to benchmark")
    risks = (
        strongest_reason_not,
        "the chosen candidate still needs packaging pressure-testing before it is clearly worth making",
    )
    return {
        "decision": decision,
        "confidence": 0.77 if decision == "pass" else 0.61 if decision == "hold" else 0.46,
        "total_score": total_score,
        "selected_candidate": best["candidate"],
        "dimension_scores": dimension_scores,
        "top_reasons": top_reasons,
        "strongest_reason_to_make": strongest_reason_to_make,
        "strongest_reason_not": strongest_reason_not,
        "next_action": next_action,
        "warnings": tuple(warnings),
        "risks": tuple(risks),
    }


def score_candidate(candidate: Mapping[str, object]) -> Mapping[str, int]:
    """Score one candidate across generic validation dimensions."""

    summary = str(candidate.get("short_concept_summary", "")).strip()
    why_it_matters = str(candidate.get("why_it_matters", "")).strip()
    why_it_fits = str(candidate.get("why_it_fits_the_creator", "") or candidate.get("why_it_fits_creator", "")).strip()
    tension = str(candidate.get("tension_or_curiosity", "")).strip()
    proof = str(candidate.get("proof_promise", "")).strip()
    references = str(candidate.get("best_fit_references", "")).strip()
    risk = str(candidate.get("biggest_risk", "")).strip().lower()

    originality = 58
    if summary:
        originality += 10
    if any(word in summary.lower() for word in ("system", "constraint", "experiment", "build", "proof")):
        originality += 10
    if "remix" in str(candidate.get("hold_vs_remix", "")).lower():
        originality += 6

    proof_strength = 44
    if proof:
        proof_strength += 24
    if references and "none" not in references.lower():
        proof_strength += 12
    if any(word in risk for word in ("weak", "abstract", "broad", "payoff")):
        proof_strength -= 10

    audience_pull = 46
    if why_it_matters:
        audience_pull += 18
    if tension:
        audience_pull += 16
    if any(word in tension.lower() for word in ("can", "what if", "why", "how")):
        audience_pull += 6

    creator_fit = 45
    if why_it_fits:
        creator_fit += 24
    if any(word in why_it_fits.lower() for word in ("creator", "builder", "problem", "proof")):
        creator_fit += 10

    execution_realism = 50
    if proof:
        execution_realism += 12
    if any(word in summary.lower() for word in ("real", "working", "attempt", "test", "build")):
        execution_realism += 10
    if any(word in risk for word in ("gimmick", "abstract", "broad", "payoff", "weak")):
        execution_realism -= 12

    return {
        "originality": clamp_score(originality),
        "proof_strength": clamp_score(proof_strength),
        "audience_pull": clamp_score(audience_pull),
        "creator_fit": clamp_score(creator_fit),
        "execution_realism": clamp_score(execution_realism),
    }


def derive_make_reason(candidate: Mapping[str, object], scores: Mapping[str, int]) -> str:
    """Choose the strongest reason to make the selected candidate."""

    best_dimension = max(scores.items(), key=lambda item: item[1])[0]
    if best_dimension == "proof_strength":
        return str(candidate.get("proof_promise", "the proof path feels strong enough to earn the click")).strip()
    if best_dimension == "audience_pull":
        return str(candidate.get("tension_or_curiosity", "the tension is strong enough to make people care")).strip()
    if best_dimension == "creator_fit":
        return str(
            candidate.get("why_it_fits_the_creator", "") or candidate.get("why_it_fits_creator", "")
        ).strip()
    return str(candidate.get("why_it_matters", "the concept has real long-form upside")).strip()


def render_validation_output(
    packet: ExecutionPacket,
    candidates: Sequence[Mapping[str, object]],
    evaluation: Mapping[str, object],
) -> str:
    """Render a real generic validation artifact."""

    selected = evaluation["selected_candidate"]
    lines = [
        "_Generated by `validation_agent` on attempt {0}/{1}._".format(
            packet.attempt_number,
            packet.max_attempts,
        ),
        "",
        "**Decision Summary**",
        "- evaluated candidate count: {0}".format(len(candidates)),
        "- chosen candidate: {0}".format(selected.get("angle_label", "none")),
        "- candidate concept: {0}".format(selected.get("short_concept_summary", "none")),
        "- pass / hold / fail: {0}".format(evaluation["decision"]),
        "- total score: {0}/100".format(evaluation["total_score"]),
        "",
        "**Per-Dimension Score**",
    ]
    for label, score in evaluation["dimension_scores"].items():
        lines.append("- {0}: {1}/100".format(label.replace("_", " "), score))

    lines.extend(["", "**Top Reasons For Decision**"])
    lines.extend("- {0}".format(reason) for reason in evaluation["top_reasons"])

    lines.extend(
        [
            "",
            "**Strongest Reason To Make It**",
            "- {0}".format(evaluation["strongest_reason_to_make"]),
            "",
            "**Strongest Reason Not To Make It**",
            "- {0}".format(evaluation["strongest_reason_not"]),
            "",
            "**Candidate Snapshot**",
        ]
    )
    for index, candidate in enumerate(candidates[:3], start=1):
        lines.append(
            "{0}. {1} | proof promise: {2} | risk: {3}".format(
                index,
                candidate.get("angle_label", "candidate"),
                candidate.get("proof_promise", "n/a"),
                candidate.get("biggest_risk", "n/a"),
            )
        )

    lines.extend(
        [
            "",
            "**Next Recommended Action**",
            "- {0}".format(evaluation["next_action"]),
        ]
    )
    if evaluation["warnings"]:
        lines.extend(["", "**Warnings**"])
        lines.extend("- {0}".format(note) for note in evaluation["warnings"])
    return "\n".join(lines).strip()


def parse_validation_context(text: str) -> Mapping[str, object]:
    """Extract key packaging context from the validation artifact."""

    context = {
        "decision": extract_labeled_value(text, "pass / hold / fail") or "hold",
        "chosen_candidate": extract_labeled_value(text, "chosen candidate") or "candidate",
        "candidate_concept": extract_labeled_value(text, "candidate concept") or "build a stronger concept",
        "strongest_reason_to_make": extract_bullet_under_heading(text, "**Strongest Reason To Make It**"),
        "strongest_reason_not": extract_bullet_under_heading(text, "**Strongest Reason Not To Make It**"),
        "warnings": tuple(extract_bullets_under_heading(text, "**Warnings**")),
    }
    return context


def build_packaging_directions(
    packaging_context: Mapping[str, object],
    count: int = 9,
) -> Sequence[Mapping[str, object]]:
    """Build generic title-thumbnail directions from validation context."""

    concept = str(packaging_context.get("candidate_concept", "")).strip()
    topic = extract_topic_phrase(concept, limit=4)
    proof_reason = str(packaging_context.get("strongest_reason_to_make", "")).strip()
    risk_reason = str(packaging_context.get("strongest_reason_not", "")).strip()
    buckets = [
        "proof_build",
        "broken_system",
        "challenge",
        "before_after",
        "contrarian",
        "curiosity",
        "simple_lesson",
        "result_metric",
        "documentary",
    ]
    titles = [
        "I Tried Solving {0}".format(title_case_phrase(topic)),
        "How To Fix {0}".format(title_case_phrase(topic)),
        "Can One System Fix {0}?".format(title_case_phrase(topic)),
        "Why {0} Breaks".format(title_case_phrase(topic)),
        "I Built a Better Way To Handle {0}".format(title_case_phrase(topic)),
        "The Hidden Bottleneck Behind {0}".format(title_case_phrase(topic)),
        "What Solving {0} Taught Me".format(title_case_phrase(topic)),
        "The Fastest Way To Understand {0}".format(title_case_phrase(topic)),
        "I Tested a New Way To Solve {0}".format(title_case_phrase(topic)),
    ]
    thumbnail_frames = [
        "creator with prototype or workflow map in the problem world",
        "creator facing the broken system with one clear visual bottleneck",
        "creator under visible constraints with timer / stakes framing",
        "before vs after split with creator connecting both sides",
        "creator pointing at the assumption everyone gets wrong",
        "creator reacting to one surprising contradiction in the system",
        "creator plus one simple diagram that makes the lesson obvious",
        "creator next to one result or metric that proves movement",
        "creator in a documentary-style scene from the real problem world",
    ]
    click_loops = [
        "proof loop",
        "broken-system tension",
        "challenge tension",
        "transformation clarity",
        "contrarian reframe",
        "curiosity gap",
        "practical lesson",
        "measurable payoff",
        "cinematic real-world proof",
    ]

    directions = []
    for index in range(min(count, len(buckets))):
        bucket = buckets[index]
        title = titles[index]
        thumbnail = thumbnail_frames[index]
        directions.append(
            {
                "rank": index + 1,
                "bucket": bucket,
                "title": title,
                "thumbnail_concept": thumbnail,
                "designer_ready_thumbnail_brief": (
                    "Main subject: creator. Setting: {0}. Focal point: the clearest visual proof of `{1}`. "
                    "Use a readable, uncluttered composition with no more than 3 major visual elements."
                ).format(thumbnail, topic),
                "click_logic": "{0} using the concept's main reason to make it: {1}".format(
                    click_loops[index],
                    proof_reason or "show real proof fast",
                ),
                "risk_or_weakness": risk_reason or "could feel broad if the visual proof world stays generic",
            }
        )
    return tuple(directions)


def render_packaging_output(
    packet: ExecutionPacket,
    packaging_context: Mapping[str, object],
    directions: Sequence[Mapping[str, object]],
) -> str:
    """Render the generic packaging artifact."""

    lines = [
        "_Generated by `packaging_agent` on attempt {0}/{1}._".format(
            packet.attempt_number,
            packet.max_attempts,
        ),
        "",
        "**Packaging Context**",
        "- validation decision: {0}".format(packaging_context["decision"]),
        "- chosen candidate: {0}".format(packaging_context["chosen_candidate"]),
        "- candidate concept: {0}".format(packaging_context["candidate_concept"]),
        "",
        "**Ranked Title + Thumbnail Pairs**",
    ]
    for direction in directions:
        lines.extend(
            [
                "{0}. **{1}**".format(direction["rank"], direction["bucket"]),
                "- title: {0}".format(direction["title"]),
                "- thumbnail concept: {0}".format(direction["thumbnail_concept"]),
                "- click logic: {0}".format(direction["click_logic"]),
                "- risk or weakness: {0}".format(direction["risk_or_weakness"]),
                "- designer-ready thumbnail brief: {0}".format(direction["designer_ready_thumbnail_brief"]),
                "",
            ]
        )
    lines.extend(["**Top 3 Recommended Pairs**"])
    for direction in directions[:3]:
        lines.append(
            "- rank {0}: {1} | {2}".format(
                direction["rank"],
                direction["title"],
                direction["thumbnail_concept"],
            )
        )
    return "\n".join(lines).strip()


def parse_packaging_context(text: str) -> Mapping[str, object]:
    """Choose the strongest available packaging pair for draft direction."""

    pair_pattern = re.compile(r"^\d+\.\s+\*\*(.+?)\*\*$")
    directions = []
    current = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = pair_pattern.match(line)
        if match:
            if current:
                directions.append(current)
            current = {"bucket": match.group(1).strip()}
            continue
        if current and line.startswith("- ") and ": " in line:
            key, value = line[2:].split(": ", 1)
            current[normalize_key(key)] = value.strip()
    if current:
        directions.append(current)

    selected = directions[0] if directions else {}
    warnings = []
    if not directions:
        warnings.append("no parseable packaging directions were found, so draft direction is using a fallback")
    return {
        "title": selected.get("title", "How To Turn This Idea Into A Strong Video"),
        "thumbnail_concept": selected.get("thumbnail_concept", "creator plus one clear proof visual"),
        "click_logic": selected.get("click_logic", "clarity and proof"),
        "bucket": selected.get("bucket", "fallback"),
        "risk": selected.get("risk_or_weakness", "the package may still be too broad"),
        "warnings": tuple(warnings),
    }


def build_draft_direction_plan(packaging_choice: Mapping[str, object]) -> Mapping[str, object]:
    """Generate a generic draft-direction plan from the chosen packaging pair."""

    title = str(packaging_choice["title"]).strip()
    topic = extract_topic_phrase(title, limit=5)
    thesis = "Use `{0}` to prove a transferable builder lesson through real process, tension, and payoff.".format(title)
    viral_baseline = (
        "This package can work when the opening confirms the click quickly and the body keeps moving between problem, attempt, "
        "failure, insight, and proof."
    )
    payoff = "The first 60-90 seconds must prove why `{0}` matters and why the viewer should trust the attempt.".format(
        topic
    )
    intro_options = (
        {
            "type": "action_hook",
            "opening": "Start with the creator already inside the problem, showing the first concrete attempt.",
            "why": "confirms the click fast and makes the experiment feel real",
        },
        {
            "type": "contrarian_hook",
            "opening": "Open with the assumption most people make about the problem, then overturn it immediately.",
            "why": "creates tension and intellectual curiosity",
        },
        {
            "type": "curiosity_hook",
            "opening": "Show the strange contradiction in the system before revealing the attempted fix.",
            "why": "creates an open loop before explanation begins",
        },
    )
    outline = (
        "Promise confirmation -> real problem reality -> what most people miss -> the creator's attempt -> what failed -> "
        "the working insight -> final builder takeaway"
    )
    emotional_beats = (
        "curiosity -> tension -> uncertainty -> momentum -> setback -> clarity -> earned payoff"
    )
    retention_plan = (
        "Re-hook when explanation gets heavy, delay the full answer until after one failed attempt, and keep proof moments visible."
    )
    proof_plan = (
        "Show the research signal, the prototype or process, the failed assumption, and the clearest proof of progress."
    )
    writing_notes = (
        "Write in the creator's natural voice, keep the first minute tight, and protect any line that feels unusually honest or specific."
    )
    partial_scaffold = (
        "Opening image -> state the contradiction -> show first attempt -> explain the real bottleneck -> reveal what changed -> close with the builder lesson."
    )
    recommended_hook = intro_options[0]
    return {
        "thesis": thesis,
        "viral_baseline": viral_baseline,
        "packaging_payoff": payoff,
        "intro_options": intro_options,
        "recommended_hook": recommended_hook,
        "outline": outline,
        "emotional_beats": emotional_beats,
        "retention_plan": retention_plan,
        "proof_plan": proof_plan,
        "writing_notes": writing_notes,
        "partial_scaffold": partial_scaffold,
    }


def render_draft_direction_output(
    packet: ExecutionPacket,
    packaging_choice: Mapping[str, object],
    draft_plan: Mapping[str, object],
) -> str:
    """Render the generic draft-direction artifact."""

    lines = [
        "_Generated by `draft_direction_agent` on attempt {0}/{1}._".format(
            packet.attempt_number,
            packet.max_attempts,
        ),
        "",
        "**Video Thesis**",
        "- {0}".format(draft_plan["thesis"]),
        "",
        "**Viral Baseline**",
        "- {0}".format(draft_plan["viral_baseline"]),
        "",
        "**Packaging Payoff**",
        "- title: {0}".format(packaging_choice["title"]),
        "- thumbnail concept: {0}".format(packaging_choice["thumbnail_concept"]),
        "- click logic: {0}".format(packaging_choice["click_logic"]),
        "- package risk: {0}".format(packaging_choice["risk"]),
        "- what the first minute must prove: {0}".format(draft_plan["packaging_payoff"]),
        "",
        "**Intro Options**",
    ]
    for option in draft_plan["intro_options"]:
        lines.extend(
            [
                "- hook type: {0}".format(option["type"]),
                "  - opening: {0}".format(option["opening"]),
                "  - why it works: {0}".format(option["why"]),
            ]
        )
    lines.extend(
        [
            "",
            "**Recommended Hook**",
            "- type: {0}".format(draft_plan["recommended_hook"]["type"]),
            "- opening: {0}".format(draft_plan["recommended_hook"]["opening"]),
            "- reason: {0}".format(draft_plan["recommended_hook"]["why"]),
            "",
            "**Outline**",
            "- {0}".format(draft_plan["outline"]),
            "",
            "**Emotional Beats**",
            "- {0}".format(draft_plan["emotional_beats"]),
            "",
            "**Retention Plan**",
            "- {0}".format(draft_plan["retention_plan"]),
            "",
            "**Proof / Build Plan**",
            "- {0}".format(draft_plan["proof_plan"]),
            "",
            "**Partial Draft Scaffold**",
            "- {0}".format(draft_plan["partial_scaffold"]),
            "",
            "**Writing Notes**",
            "- {0}".format(draft_plan["writing_notes"]),
        ]
    )
    return "\n".join(lines).strip()


def analyze_human_draft(text: str) -> Mapping[str, object]:
    """Turn a human draft into a generic final-polish context."""

    paragraphs = [paragraph.strip() for paragraph in text.split("\n\n") if paragraph.strip()]
    if not paragraphs:
        paragraphs = [text.strip()] if text.strip() else []
    sections = build_human_draft_sections(paragraphs)
    do_not_change = pick_do_not_change_lines(paragraphs)
    polish_table = build_polish_table(paragraphs)
    metadata = build_generic_metadata(text)
    warnings = []
    if len(paragraphs) < 3:
        warnings.append("human draft is short, so production notes are being generated from limited structure")
    return {
        "sections": sections,
        "do_not_change": do_not_change,
        "polish_table": polish_table,
        "metadata": metadata,
        "warnings": tuple(warnings),
    }


def build_human_draft_sections(paragraphs: Sequence[str]) -> Sequence[Mapping[str, str]]:
    """Group a human draft into production-friendly sections."""

    if not paragraphs:
        return tuple(
            [
                {
                    "name": "Opening",
                    "script": "No human draft provided yet.",
                    "purpose": "Surface the missing-draft issue clearly.",
                    "viewer_emotion": "uncertainty",
                    "visuals": "creator on simple background explaining what is still missing",
                    "b_roll": "none until script exists",
                    "editing": "keep static and clear",
                    "music": "minimal ambient",
                    "on_screen_text": "Draft missing",
                    "retention_note": "stop and write the human draft before approving final production",
                }
            ]
        )
    names = ["Opening", "Problem / Stakes", "Attempt / Build", "Insight / Payoff", "Closing Takeaway"]
    sections = []
    for index, paragraph in enumerate(paragraphs[: len(names)]):
        sections.append(
            {
                "name": names[index],
                "script": paragraph,
                "purpose": infer_section_purpose(index, len(paragraphs)),
                "viewer_emotion": infer_viewer_emotion(index, len(paragraphs)),
                "visuals": infer_visuals(index),
                "b_roll": infer_broll(index),
                "editing": infer_editing(index),
                "music": infer_music(index),
                "on_screen_text": infer_on_screen_text(paragraph),
                "retention_note": infer_retention_note(index, len(paragraphs)),
            }
        )
    return tuple(sections)


def build_polish_table(paragraphs: Sequence[str]) -> Sequence[Mapping[str, str]]:
    """Create a few high-leverage polish suggestions."""

    suggestions = []
    if paragraphs:
        suggestions.append(
            {
                "original": shorten_text(paragraphs[0], 120),
                "suggested_polish": "Tighten the first paragraph so the click promise appears in the first two sentences.",
                "why": "opening clarity usually creates the biggest retention leverage",
                "edit_level": "flow",
            }
        )
    if len(paragraphs) > 1:
        suggestions.append(
            {
                "original": shorten_text(paragraphs[1], 120),
                "suggested_polish": "Name the real bottleneck more explicitly before moving into explanation.",
                "why": "clear stakes make the later proof feel earned",
                "edit_level": "sentence",
            }
        )
    if len(paragraphs) > 2:
        suggestions.append(
            {
                "original": shorten_text(paragraphs[-1], 120),
                "suggested_polish": "End with the sharpest builder takeaway rather than drifting into a soft close.",
                "why": "a clearer ending improves memory and strengthens the final impression",
                "edit_level": "flow",
            }
        )
    return tuple(suggestions)


def pick_do_not_change_lines(paragraphs: Sequence[str]) -> Sequence[str]:
    """Preserve a few naturally strong lines from the draft."""

    lines = []
    for paragraph in paragraphs[:2]:
        sentence = first_sentence(paragraph)
        if sentence:
            lines.append(sentence)
    if paragraphs:
        last = first_sentence(paragraphs[-1])
        if last and last not in lines:
            lines.append(last)
    return tuple(lines[:3])


def build_generic_metadata(text: str) -> Mapping[str, object]:
    """Produce generic description/tags/pinned-comment ideas."""

    topic = title_case_phrase(extract_topic_phrase(text, limit=5))
    description = "A builder-focused breakdown of {0}, showing the problem, the attempt, and the payoff.".format(topic)
    tags = [extract_topic_phrase(text, limit=1), "problem solving", "build in public", "long form youtube"]
    cleaned_tags = [tag.strip() for tag in tags if tag.strip()]
    return {
        "description": description,
        "tags": tuple(cleaned_tags),
        "pinned_comment": "What part of this build or system would you want explored next?",
    }


def render_final_production_output(
    packet: ExecutionPacket,
    production_context: Mapping[str, object],
) -> str:
    """Render the generic final-production artifact."""

    lines = [
        "_Generated by `final_production_agent` on attempt {0}/{1}._".format(
            packet.attempt_number,
            packet.max_attempts,
        ),
        "",
        "**Polish Table**",
    ]
    for row in production_context["polish_table"]:
        lines.extend(
            [
                "- Original: {0}".format(row["original"]),
                "  - Suggested Polish: {0}".format(row["suggested_polish"]),
                "  - Why: {0}".format(row["why"]),
                "  - Edit Level: {0}".format(row["edit_level"]),
            ]
        )
    lines.extend(["", "**Do-Not-Change Lines**"])
    lines.extend("- {0}".format(line) for line in production_context["do_not_change"])
    lines.extend(["", "**Production Script By Section**"])
    for section in production_context["sections"]:
        lines.extend(
            [
                "- Section Name: {0}".format(section["name"]),
                "  - Script / Key Lines: {0}".format(shorten_text(section["script"], 220)),
                "  - Purpose: {0}".format(section["purpose"]),
                "  - Viewer Emotion: {0}".format(section["viewer_emotion"]),
                "  - Visuals: {0}".format(section["visuals"]),
                "  - B-roll: {0}".format(section["b_roll"]),
                "  - Editing Notes: {0}".format(section["editing"]),
                "  - Music Notes: {0}".format(section["music"]),
                "  - On-Screen Text: {0}".format(section["on_screen_text"]),
                "  - Retention Note: {0}".format(section["retention_note"]),
            ]
        )
    lines.extend(
        [
            "",
            "**Metadata**",
            "- description: {0}".format(production_context["metadata"]["description"]),
            "- tags: {0}".format(", ".join(production_context["metadata"]["tags"])),
            "- pinned comment idea: {0}".format(production_context["metadata"]["pinned_comment"]),
        ]
    )
    if production_context["warnings"]:
        lines.extend(["", "**Warnings**"])
        lines.extend("- {0}".format(note) for note in production_context["warnings"])
    return "\n".join(lines).strip()


def clamp_score(value: int, minimum: int = 20, maximum: int = 95) -> int:
    """Clamp a score into a stable range."""

    return max(minimum, min(maximum, int(value)))


def extract_labeled_value(text: str, label: str) -> str:
    """Extract the value from a bullet like `- label: value`."""

    needle = "- {0}:".format(label.lower())
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.lower().startswith(needle):
            return line.split(":", 1)[1].strip()
    return ""


def extract_bullet_under_heading(text: str, heading: str) -> str:
    """Return the first bullet under a bold heading block."""

    bullets = extract_bullets_under_heading(text, heading)
    return bullets[0] if bullets else ""


def extract_bullets_under_heading(text: str, heading: str) -> Sequence[str]:
    """Collect bullets immediately under a bold heading."""

    lines = text.splitlines()
    collecting = False
    values = []
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            if collecting and values:
                break
            continue
        if line == heading:
            collecting = True
            continue
        if collecting:
            if line.startswith("**") and values:
                break
            if line.startswith("- "):
                values.append(line[2:].strip())
    return tuple(values)


def title_case_phrase(text: str) -> str:
    """A lightweight title-casing helper for generic packaging."""

    words = [word for word in text.split() if word]
    return " ".join(word.capitalize() for word in words) or "This System"


def shorten_text(text: str, limit: int = 120) -> str:
    """Shorten text safely for compact output blocks."""

    collapsed = " ".join(text.split())
    return collapsed[:limit] + ("..." if len(collapsed) > limit else "")


def first_sentence(text: str) -> str:
    """Extract the first sentence-ish chunk from a paragraph."""

    cleaned = " ".join(text.split())
    if not cleaned:
        return ""
    parts = re.split(r"(?<=[.!?])\s+", cleaned, maxsplit=1)
    return parts[0].strip()


def infer_section_purpose(index: int, total: int) -> str:
    """Generic purpose labels for production sections."""

    if index == 0:
        return "confirm the click and create immediate context"
    if index == total - 1:
        return "land the payoff and close with a clear takeaway"
    if index == 1:
        return "make the problem and stakes feel concrete"
    if index == 2:
        return "show the attempt or build process becoming real"
    return "move the story toward proof and understanding"


def infer_viewer_emotion(index: int, total: int) -> str:
    """Generic emotional labels for production sections."""

    if index == 0:
        return "curiosity"
    if index == total - 1:
        return "clarity"
    if index == 1:
        return "tension"
    if index == 2:
        return "momentum"
    return "interest"


def infer_visuals(index: int) -> str:
    """Generic visuals per section position."""

    if index == 0:
        return "creator on camera with the clearest visual sign of the problem"
    if index == 1:
        return "real-world problem context, interface, or system map"
    if index == 2:
        return "prototype, test footage, or build process"
    if index == 3:
        return "diagram, result screen, or side-by-side explanation"
    return "creator on camera with selective supporting visuals"


def infer_broll(index: int) -> str:
    """Generic B-roll guidance per section."""

    if index == 0:
        return "tight inserts of the problem world or system"
    if index == 1:
        return "specific environmental B-roll that makes the stakes real"
    if index == 2:
        return "screen captures, build footage, or experimentation clips"
    if index == 3:
        return "result states, proof visuals, or clean overlays"
    return "only add B-roll if it clarifies the point"


def infer_editing(index: int) -> str:
    """Generic editing notes per section."""

    if index == 0:
        return "cut quickly enough to confirm the click, then settle"
    if index == 2:
        return "slightly faster pacing to give the build momentum"
    return "keep pacing controlled and documentary-like"


def infer_music(index: int) -> str:
    """Generic music notes per section."""

    if index == 0:
        return "light tension bed"
    if index == 2:
        return "subtle pulse for progress"
    if index == 3:
        return "hopeful rise without becoming triumphant too early"
    return "minimal instrumental support"


def infer_on_screen_text(paragraph: str) -> str:
    """Pick one short on-screen text cue from a paragraph."""

    phrase = extract_topic_phrase(paragraph, limit=4)
    return title_case_phrase(phrase) if phrase else "Key Insight"


def infer_retention_note(index: int, total: int) -> str:
    """Generic retention note per section."""

    if index == 0:
        return "confirm the package promise within the first 30 seconds"
    if index == total - 1:
        return "end with a strong takeaway, not a fade-out"
    return "add one re-hook before the section gets too explanatory"


def render_pattern_summary(patterns: Mapping[str, int]) -> str:
    """Render title pattern counts in one line."""

    if not patterns:
        return "not enough signal"
    order = ["first_person", "question", "numbers", "how_to", "proof_verbs"]
    parts = []
    for key in order:
        if key in patterns:
            parts.append("{0}={1}".format(key, patterns[key]))
    return ", ".join(parts) if parts else "not enough signal"


def deduplicate_strings(values: Sequence[str]) -> Sequence[str]:
    """Preserve order while deduplicating strings."""

    seen = []
    for value in values:
        text = str(value).strip()
        if not text or text in seen:
            continue
        seen.append(text)
    return tuple(seen)


def extract_numbered_items(text: str) -> Iterable[str]:
    """Extract numbered list items from a markdown section."""

    items = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line[0].isdigit() and ". " in line:
            _, value = line.split(". ", 1)
            items.append(value.strip())
    return items


def extract_bullets(text: str) -> Iterable[str]:
    """Extract simple bullet items from a markdown section."""

    items = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("- "):
            items.append(line[2:].strip())
    return items


def summarize_read_sections(read_sections: Mapping[str, str]) -> Dict[str, str]:
    """Summarize the sections the worker is consuming."""

    summaries: Dict[str, str] = {}
    for heading, text in read_sections.items():
        collapsed = " ".join(text.split())
        if not collapsed:
            summaries[heading] = "_Empty input section._"
            continue
        summaries[heading] = collapsed[:280] + ("..." if len(collapsed) > 280 else "")
    return summaries
