# Skill Name

Use this file as a template for one reusable skill.

Place real skills at:

```text
skill/<skill_pack>/<skill_name>/SKILL.md
```

## Purpose

What job does this skill help the worker do?

## When To Use

Which workflow stages or agent roles should load this skill?

## Inputs

The worker should expect:

- relevant content item sections
- creator profile
- workflow stage description
- prior stage artifacts
- relevant memory
- evidence, if the stage uses providers

## Output Contract

The worker should produce:

- required output sections
- concise decision summary
- evidence references, if used
- warnings or uncertainty
- recommended next action

## Process

1. Read the stage goal.
2. Read the creator profile.
3. Read relevant input sections.
4. Apply this skill's quality bar.
5. Produce only the sections owned by the stage.
6. Avoid rewriting locked or unrelated sections.

## Quality Bar

Define what good output looks like.

Examples:

- specific instead of generic
- evidence-backed instead of vibes-only
- aligned with creator taste
- clear enough for the next stage to use
- honest about uncertainty

## Anti-Patterns

Define what this skill should prevent.

Examples:

- vague recommendations
- fake certainty
- trend-chasing without fit
- copying competitors
- producing output that the next stage cannot use

## Failure Behavior

If the worker cannot complete the job, it should say why and return the best partial output instead of pretending.

