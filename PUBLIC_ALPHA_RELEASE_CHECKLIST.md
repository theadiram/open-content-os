# Public Alpha Release Checklist

Use this before publishing the repository.

## Repository Basics

- [ ] Confirm repository name and description.
- [ ] Confirm MIT license is acceptable.
- [ ] Confirm no private creator data is committed.
- [ ] Confirm no API keys or `.env` files are committed.
- [ ] Confirm runtime folders are ignored.
- [ ] Confirm README explains public-alpha status clearly.

## Verification

- [ ] Run `python3 -m unittest discover -s tests -q`.
- [ ] Run `python3 -m content_agent_framework doctor`.
- [ ] Run `python3 -m content_agent_framework init /tmp/ocf_release_smoke --force`.
- [ ] Run `python3 -m content_agent_framework --project-root /tmp/ocf_release_smoke doctor`.
- [ ] Run one stage in the smoke project.
- [ ] Run `python3 -m content_agent_framework run-demo --target-dir /tmp/ocf_demo --force`.
- [ ] Run `python3 -m content_agent_framework --project-root examples/creator_packs/real_problem_solver doctor`.
- [ ] Confirm GitHub Actions passes after push.

## Docs

- [ ] README quickstart works.
- [ ] `docs/GETTING_STARTED.md` works.
- [ ] `docs/CUSTOMIZATION_WALKTHROUGH.md` works.
- [ ] `docs/PROVIDER_SETUP.md` has no real secrets.
- [ ] `docs/SAMPLE_RUN.md` reflects current demo behavior.
- [ ] `docs/CUSTOM_WORKER_TUTORIAL.md` works.
- [ ] `AGENTS.md` gives enough instructions for Codex/Claude Code.
- [ ] Changelog reflects the release.

## Examples

- [ ] `examples/content_item_template.md` is copyable.
- [ ] `examples/creator_profile_template.md` is copyable.
- [ ] `examples/workflow_pack_template/workflow.json` is valid.
- [ ] `examples/creator_packs/real_problem_solver/` is complete.
- [ ] Provider adapter examples are clearly labeled as examples.

## Release Notes

- [ ] State that this is a public alpha.
- [ ] Explain what works today.
- [ ] Explain what is intentionally not done yet.
- [ ] Invite issues for provider adapters, workflow packs, and docs.
