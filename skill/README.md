# Skill Packs

This folder contains reusable skill-pack templates for the framework.

The generic framework should not hardcode one creator's taste into the engine.

Instead:

- workflows point to a skill pack
- each stage declares which skill templates it needs
- the coordinator checks whether those templates exist

The current scaffold includes:

- `generic_longform/`

That pack is intentionally generic.

It mirrors the structure of a serious long-form content system without carrying one creator's personal voice or niche.

Later, a creator-specific pack can live alongside it.

Examples:

```text
skill/
  generic_longform/
    brand_context/
      SKILL.md
    research/
      SKILL.md
    idea_generation/
      SKILL.md
    idea_validation/
      SKILL.md
    packaging/
      SKILL.md
    draft_direction/
      SKILL.md
    final_production/
      SKILL.md
    feedback_interpreter/
      SKILL.md
    memory_extractor/
      SKILL.md
    section_locking_rules/
      SKILL.md
  adiram_longform/
    brand_context/
      SKILL.md
    youtube_research/
      SKILL.md
    idea_generation/
      SKILL.md
    idea_validation/
      SKILL.md
    title_thumbnail_directions/
      SKILL.md
    draft_script/
      SKILL.md
    final_script_production/
      SKILL.md
```
