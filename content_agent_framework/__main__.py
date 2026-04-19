"""CLI for the generic framework scaffold."""

import argparse
from pathlib import Path

from .doctor import run_doctor
from .execution import StageExecutor
from .evidence import EvidenceStore
from .evaluation import EvaluationEngine
from .locks import LockController
from .memory import MemoryController
from .orchestrator import WorkflowOrchestrator
from .project import FrameworkProject, load_content_item
from .provider_guide import build_provider_guide
from .queue import QueueRunner
from .review import ReviewController
from .scaffold import create_content_item, export_pack, import_pack, init_project, project_status, run_demo
from .tooling import ProviderRegistry
from .worker_loading import build_worker_registry


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ocf")
    parser.add_argument(
        "--project-root",
        default=".",
        help="Path to the framework project root. Defaults to the current directory.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list-workflows", help="List discovered workflow packs.")
    subparsers.add_parser("list-profiles", help="List discovered creator profiles.")
    subparsers.add_parser("list-skill-packs", help="List discovered skill packs and their templates.")
    subparsers.add_parser("list-eval-packs", help="List discovered eval packs and their stage definitions.")
    subparsers.add_parser("list-providers", help="List configured provider families and missing env vars.")
    subparsers.add_parser("list-capabilities", help="List external capabilities exposed by the provider layer.")
    subparsers.add_parser("list-content", help="List markdown content items.")
    status_parser = subparsers.add_parser("status", help="Show status for all content items.")
    status_parser.add_argument("--details", action="store_true", help="Show blockers, next action, and eval details.")
    subparsers.add_parser("dashboard", help="Show a detailed terminal dashboard for content items.")

    doctor_parser = subparsers.add_parser("doctor", help="Check project structure, config, workflows, content, workers, and providers.")
    doctor_parser.add_argument("--providers", action="store_true", help="Show provider setup guidance after the health check.")

    provider_guide_parser = subparsers.add_parser("provider-guide", help="Show setup guidance for one provider or all providers.")
    provider_guide_parser.add_argument("provider", nargs="?", default="all", help="Provider name, for example youtube, transcript, web_search, or web_fetch.")

    init_parser = subparsers.add_parser("init", help="Initialize a new framework project scaffold.")
    init_parser.add_argument("target_dir", nargs="?", default=None, help="Optional target directory. Defaults to --project-root.")
    init_parser.add_argument("--name", default="open_content_framework_project", help="Project name for ocf.toml.")
    init_parser.add_argument("--workflow", default="generic_longform", help="Default workflow id to generate.")
    init_parser.add_argument("--profile", default="generic_builder", help="Default creator profile id to generate.")
    init_parser.add_argument("--skill-pack", default="generic_longform", help="Default skill pack id to generate.")
    init_parser.add_argument("--force", action="store_true", help="Overwrite existing scaffold files.")

    new_item_parser = subparsers.add_parser("new-item", help="Create a new markdown content item.")
    new_item_parser.add_argument("title", help="Content item title.")
    new_item_parser.add_argument("--id", default="", help="Optional item id/filename stem.")
    new_item_parser.add_argument("--raw-idea", default="", help="Initial raw idea text.")
    new_item_parser.add_argument("--workflow", default="", help="Workflow id. Defaults to ocf.toml.")
    new_item_parser.add_argument("--profile", default="", help="Creator profile id. Defaults to ocf.toml.")
    new_item_parser.add_argument("--priority", default="normal", help="Priority value for queue sorting.")
    new_item_parser.add_argument("--force", action="store_true", help="Overwrite an existing content item.")

    import_pack_parser = subparsers.add_parser("import-pack", help="Copy a creator/framework pack into a target project directory.")
    import_pack_parser.add_argument("source_dir", help="Source pack directory.")
    import_pack_parser.add_argument("target_dir", help="Target project directory.")
    import_pack_parser.add_argument("--force", action="store_true", help="Overwrite existing files in the target.")

    export_pack_parser = subparsers.add_parser("export-pack", help="Export this project's customizable layer into a shareable pack.")
    export_pack_parser.add_argument("target_dir", help="Target pack directory.")
    export_pack_parser.add_argument("--include-content", action="store_true", help="Include content/*.md in the exported pack.")
    export_pack_parser.add_argument("--force", action="store_true", help="Overwrite existing files in the target.")

    run_demo_parser = subparsers.add_parser("run-demo", help="Create a demo project, run the first stage, and print output paths.")
    run_demo_parser.add_argument("--target-dir", default="", help="Optional target directory. Defaults to a temp directory.")
    run_demo_parser.add_argument("--force", action="store_true", help="Overwrite target files if --target-dir already exists.")

    inspect_parser = subparsers.add_parser("inspect-item", help="Inspect a markdown content item.")
    inspect_parser.add_argument("item_path", help="Path to a content item markdown file.")

    plan_parser = subparsers.add_parser("plan", help="Show the orchestrator plan for a content item.")
    plan_parser.add_argument("item_path", help="Path to a content item markdown file.")

    run_parser = subparsers.add_parser("run-stage", help="Execute the current stage for a content item.")
    run_parser.add_argument("item_path", help="Path to a content item markdown file.")

    queue_parser = subparsers.add_parser("run-queue", help="Run all eligible content items through automated stages.")
    queue_parser.add_argument("--limit", type=int, default=None, help="Optional maximum number of runnable items to process.")

    eval_parser = subparsers.add_parser("eval-stage", help="Evaluate a stage artifact and write an eval record.")
    eval_parser.add_argument("item_path", help="Path to a content item markdown file.")
    eval_parser.add_argument("stage_name", nargs="?", default=None, help="Optional explicit stage name. Defaults to current stage.")

    approve_parser = subparsers.add_parser("review-approve", help="Approve the current stage or human checkpoint.")
    approve_parser.add_argument("item_path", help="Path to a content item markdown file.")
    approve_parser.add_argument("--note", default="", help="Optional review note.")
    approve_parser.add_argument("--top-choices", default="", help="Comma-separated top three packaging pairs when relevant.")
    approve_parser.add_argument("--primary-choice", default="", help="Primary selected packaging pair when relevant.")

    revise_parser = subparsers.add_parser("review-revise", help="Request a revision and rerun the target worker stage.")
    revise_parser.add_argument("item_path", help="Path to a content item markdown file.")
    revise_parser.add_argument("--note", required=True, help="Required revision note.")

    reject_parser = subparsers.add_parser("review-reject", help="Reject the current reviewed stage and block further progress.")
    reject_parser.add_argument("item_path", help="Path to a content item markdown file.")
    reject_parser.add_argument("--note", required=True, help="Required rejection note.")

    complete_parser = subparsers.add_parser("complete-human-stage", help="Complete a human-owned stage like human writing.")
    complete_parser.add_argument("item_path", help="Path to a content item markdown file.")
    complete_parser.add_argument("--note", default="", help="Optional completion note.")

    skip_parser = subparsers.add_parser("skip-to-stage", help="Explicitly move a content item to another stage.")
    skip_parser.add_argument("item_path", help="Path to a content item markdown file.")
    skip_parser.add_argument("target_stage", help="Target workflow stage name.")
    skip_parser.add_argument("--note", default="", help="Optional note explaining the override.")

    lock_list_parser = subparsers.add_parser("list-locks", help="Inspect the current lock state for a content item.")
    lock_list_parser.add_argument("item_path", help="Path to a content item markdown file.")

    lock_parser = subparsers.add_parser("lock-section", help="Explicitly lock one or more sections.")
    lock_parser.add_argument("item_path", help="Path to a content item markdown file.")
    lock_parser.add_argument("sections", nargs="+", help="Section names to lock.")
    lock_parser.add_argument("--note", default="", help="Optional note.")
    lock_parser.add_argument("--source-action", default="manual_lock", help="Source action label.")

    unlock_parser = subparsers.add_parser("unlock-section", help="Explicitly unlock one or more sections.")
    unlock_parser.add_argument("item_path", help="Path to a content item markdown file.")
    unlock_parser.add_argument("sections", nargs="+", help="Section names to unlock.")
    unlock_parser.add_argument("--note", default="", help="Optional note.")
    unlock_parser.add_argument("--source-action", default="manual_unlock", help="Source action label.")

    list_memory_parser = subparsers.add_parser("list-memory", help="List stored memory entries.")
    list_memory_parser.add_argument("--memory-type", default=None, help="Optional memory type filter.")
    list_memory_parser.add_argument("--status", default=None, help="Optional memory status filter.")

    promote_memory_parser = subparsers.add_parser("promote-memory", help="Promote one memory entry.")
    promote_memory_parser.add_argument("entry_path", help="Path to a memory entry file.")
    promote_memory_parser.add_argument("--note", default="", help="Optional note.")

    reject_memory_parser = subparsers.add_parser("reject-memory", help="Reject one memory entry.")
    reject_memory_parser.add_argument("entry_path", help="Path to a memory entry file.")
    reject_memory_parser.add_argument("--note", default="", help="Optional note.")

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    project_root = Path(args.project_root).resolve()

    if args.command == "init":
        target = Path(args.target_dir).resolve() if args.target_dir else project_root
        report = init_project(
            target,
            name=args.name,
            workflow=args.workflow,
            profile=args.profile,
            skill_pack=args.skill_pack,
            force=args.force,
        )
        for line in report.render_lines():
            print(line)
        return 0 if report.success else 1

    if args.command == "new-item":
        report = create_content_item(
            project_root,
            title=args.title,
            item_id=args.id,
            raw_idea=args.raw_idea,
            workflow=args.workflow,
            profile=args.profile,
            priority=args.priority,
            force=args.force,
        )
        for line in report.render_lines():
            print(line)
        return 0 if report.success else 1

    if args.command == "import-pack":
        report = import_pack(args.source_dir, args.target_dir, force=args.force)
        for line in report.render_lines():
            print(line)
        return 0 if report.success else 1

    if args.command == "export-pack":
        report = export_pack(project_root, args.target_dir, include_content=args.include_content, force=args.force)
        for line in report.render_lines():
            print(line)
        return 0 if report.success else 1

    if args.command == "run-demo":
        report = run_demo(project_root, target_dir=args.target_dir, force=args.force)
        for line in report.render_lines():
            print(line)
        return 0 if report.success else 1

    if args.command == "doctor":
        report = run_doctor(project_root)
        for line in report.render_lines():
            print(line)
        if args.providers:
            guide = build_provider_guide("all")
            for line in guide.render_lines():
                print(line)
        return 0 if report.ok else 1

    if args.command == "provider-guide":
        report = build_provider_guide(args.provider)
        for line in report.render_lines():
            print(line)
        return 0 if report.success else 1

    if args.command == "status":
        report = project_status(project_root, detailed=args.details)
        for line in report.render_lines():
            print(line)
        return 0 if report.success else 1

    if args.command == "dashboard":
        report = project_status(project_root, detailed=True)
        for line in report.render_lines():
            print(line)
        return 0 if report.success else 1

    project = FrameworkProject.load(project_root)
    memory_controller = MemoryController(project=project)
    evaluator = EvaluationEngine(project=project, memory_controller=memory_controller)
    provider_registry = ProviderRegistry.build_default()
    evidence_store = EvidenceStore.from_project_root(project_root)
    worker_registry = build_worker_registry(project_root, project.config)
    executor = StageExecutor(
        project=project,
        worker_registry=worker_registry,
        evaluator=evaluator,
        memory_controller=memory_controller,
        provider_registry=provider_registry,
        evidence_store=evidence_store,
    )

    if args.command == "list-workflows":
        for workflow in project.list_workflows():
            print("{0}: {1}".format(workflow.name, workflow.description))
        return 0

    if args.command == "list-profiles":
        for profile in project.list_creator_profiles():
            print("{0}: {1}".format(profile.identifier, profile.title))
        return 0

    if args.command == "list-skill-packs":
        for pack in project.list_skill_packs():
            print("{0}: {1}".format(pack.name, ", ".join(sorted(pack.templates.keys()))))
        return 0

    if args.command == "list-eval-packs":
        for pack in project.list_eval_packs():
            print("{0}: {1}".format(pack.name, ", ".join(sorted(pack.definitions.keys()))))
        return 0

    if args.command == "list-providers":
        for status in provider_registry.list_providers():
            print(status.render_line())
        return 0

    if args.command == "list-capabilities":
        for capability in provider_registry.list_capabilities():
            print(capability.render_line())
        return 0

    if args.command == "list-content":
        for item in project.list_content_items():
            print(
                "{0}: stage={1}, workflow={2}, creator_profile={3}".format(
                    item.path.relative_to(project.root),
                    item.current_stage,
                    item.workflow,
                    item.creator_profile,
                )
            )
        return 0

    if args.command == "inspect-item":
        item = load_content_item((project_root / args.item_path).resolve())
        print("id: {0}".format(item.identifier))
        print("title: {0}".format(item.title))
        print("workflow: {0}".format(item.workflow))
        print("creator_profile: {0}".format(item.creator_profile))
        print("current_stage: {0}".format(item.current_stage))
        print("status: {0}".format(item.status))
        print("sections: {0}".format(", ".join(sorted(item.sections.keys()))))
        return 0

    if args.command == "plan":
        orchestrator = WorkflowOrchestrator(project=project)
        plan = orchestrator.plan_for_item(args.item_path)
        for line in plan.render_lines():
            print(line)
        return 0

    if args.command == "run-stage":
        outcome = executor.execute_item(args.item_path)
        for line in outcome.render_lines():
            print(line)
        return 0

    if args.command == "run-queue":
        runner = QueueRunner(project=project, executor=executor)
        report = runner.run(limit=args.limit)
        for line in report.render_lines():
            print(line)
        return 0

    if args.command == "eval-stage":
        report = evaluator.evaluate_item_stage(args.item_path, stage_name=args.stage_name)
        for line in report.render_lines():
            print(line)
        return 0

    if args.command == "review-approve":
        controller = ReviewController(
            project=project,
            executor=executor,
            evaluator=evaluator,
            memory_controller=memory_controller,
        )
        payload = build_review_payload(args)
        outcome = controller.approve(args.item_path, note=args.note, payload=payload)
        for line in outcome.render_lines():
            print(line)
        return 0

    if args.command == "review-revise":
        controller = ReviewController(
            project=project,
            executor=executor,
            evaluator=evaluator,
            memory_controller=memory_controller,
        )
        outcome = controller.revise(args.item_path, note=args.note)
        for line in outcome.render_lines():
            print(line)
        return 0

    if args.command == "review-reject":
        controller = ReviewController(
            project=project,
            executor=executor,
            evaluator=evaluator,
            memory_controller=memory_controller,
        )
        outcome = controller.reject(args.item_path, note=args.note)
        for line in outcome.render_lines():
            print(line)
        return 0

    if args.command == "complete-human-stage":
        controller = ReviewController(
            project=project,
            executor=executor,
            evaluator=evaluator,
            memory_controller=memory_controller,
        )
        outcome = controller.complete_human_stage(args.item_path, note=args.note)
        for line in outcome.render_lines():
            print(line)
        return 0

    if args.command == "skip-to-stage":
        controller = ReviewController(
            project=project,
            executor=executor,
            evaluator=evaluator,
            memory_controller=memory_controller,
        )
        outcome = controller.skip_to_stage(args.item_path, args.target_stage, note=args.note)
        for line in outcome.render_lines():
            print(line)
        return 0

    if args.command == "list-locks":
        controller = LockController(project=project)
        snapshot = controller.list_locks(args.item_path)
        for line in snapshot.render_lines():
            print(line)
        return 0

    if args.command == "lock-section":
        controller = LockController(project=project)
        outcome = controller.lock_sections(
            args.item_path,
            args.sections,
            source_action=args.source_action,
            note=args.note,
        )
        for line in outcome.render_lines():
            print(line)
        return 0

    if args.command == "unlock-section":
        controller = LockController(project=project)
        outcome = controller.unlock_sections(
            args.item_path,
            args.sections,
            source_action=args.source_action,
            note=args.note,
        )
        for line in outcome.render_lines():
            print(line)
        return 0

    if args.command == "list-memory":
        entries = memory_controller.list_entries(memory_type=args.memory_type, status=args.status)
        for entry in entries:
            for line in entry.render_lines():
                print(line)
            print("")
        return 0

    if args.command == "promote-memory":
        entry = memory_controller.promote_entry(args.entry_path, note=args.note)
        for line in entry.render_lines():
            print(line)
        return 0

    if args.command == "reject-memory":
        entry = memory_controller.reject_entry(args.entry_path, note=args.note)
        for line in entry.render_lines():
            print(line)
        return 0

    parser.error("Unknown command.")
    return 1


def build_review_payload(args):
    payload = {}
    top_choices = getattr(args, "top_choices", "")
    primary_choice = getattr(args, "primary_choice", "")
    if top_choices:
        payload["top_choices"] = [value.strip() for value in top_choices.split(",") if value.strip()]
    if primary_choice:
        payload["primary_choice"] = primary_choice.strip()
    return payload or None


if __name__ == "__main__":
    raise SystemExit(main())
