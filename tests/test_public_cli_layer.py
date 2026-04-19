"""Tests for public CLI support utilities."""

import json
import tempfile
import unittest
from pathlib import Path

from content_agent_framework.config import ProjectConfig
from content_agent_framework.doctor import run_doctor
from content_agent_framework.execution import StageExecutor
from content_agent_framework.project import FrameworkProject
from content_agent_framework.provider_guide import build_provider_guide
from content_agent_framework.scaffold import (
    create_content_item,
    export_pack,
    import_pack,
    init_project,
    project_status,
    run_demo,
)
from content_agent_framework.worker_loading import build_worker_registry


class PublicCliLayerTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_root = Path(self.temp_dir.name) / "creator_system"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_init_creates_usable_project(self):
        report = init_project(self.project_root)
        self.assertTrue(report.success)

        doctor = run_doctor(self.project_root)
        self.assertTrue(doctor.ok)

        project = FrameworkProject.load(self.project_root)
        self.assertIn("generic_longform", project.workflows)
        self.assertIn("generic_builder", project.creator_profiles)
        self.assertIn("generic_longform", project.skill_packs)
        self.assertIn("generic_longform", project.eval_packs)

        executor = StageExecutor.from_project_root(self.project_root)
        outcome = executor.execute_item(self.project_root / "content" / "first_item.md")
        self.assertTrue(outcome.success)
        self.assertEqual(outcome.stage, "ideation")
        self.assertEqual(outcome.next_stage, "validation")

    def test_new_item_uses_config_defaults(self):
        init_project(self.project_root)
        report = create_content_item(
            self.project_root,
            title="Real Problem Experiment",
            raw_idea="Can a tiny experiment solve one real workflow problem?",
        )
        self.assertTrue(report.success)
        item_path = self.project_root / "content" / "real_problem_experiment.md"
        self.assertTrue(item_path.exists())
        text = item_path.read_text(encoding="utf-8")
        self.assertIn("workflow: generic_longform", text)
        self.assertIn("creator_profile: generic_builder", text)

    def test_custom_worker_modules_extend_registry(self):
        init_project(self.project_root)
        worker_path = self.project_root / "custom_workers.py"
        worker_path.write_text(
            "\n".join(
                [
                    "from content_agent_framework.workers import BaseWorker",
                    "from content_agent_framework.contracts import WorkerResult",
                    "",
                    "class CustomWorker(BaseWorker):",
                    "    def __init__(self):",
                    "        super().__init__(role='custom_agent')",
                    "    def run(self, packet):",
                    "        return WorkerResult(writes={}, summary='custom')",
                    "",
                    "def register_workers():",
                    "    return {'custom_agent': CustomWorker()}",
                    "",
                ]
            ),
            encoding="utf-8",
        )
        config_path = self.project_root / "ocf.toml"
        text = config_path.read_text(encoding="utf-8")
        config_path.write_text(text.replace("modules = []", 'modules = ["custom_workers.py"]'), encoding="utf-8")

        config = ProjectConfig.load(self.project_root)
        registry = build_worker_registry(self.project_root, config)
        self.assertIn("custom_agent", registry)

    def test_doctor_reports_workflow_schema_errors(self):
        init_project(self.project_root)
        workflow_path = self.project_root / "workflows" / "generic_longform" / "workflow.json"
        payload = json.loads(workflow_path.read_text(encoding="utf-8"))
        del payload["stages"][0]["agent_role"]
        workflow_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        report = run_doctor(self.project_root)
        self.assertFalse(report.ok)
        self.assertTrue(any("missing required key `agent_role`" in error for error in report.errors))

    def test_doctor_reports_eval_schema_errors(self):
        init_project(self.project_root)
        eval_path = self.project_root / "evals" / "generic_longform" / "ideation.json"
        payload = json.loads(eval_path.read_text(encoding="utf-8"))
        payload["rubric_threshold"] = 150
        eval_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        report = run_doctor(self.project_root)
        self.assertFalse(report.ok)
        self.assertTrue(any("threshold must be an integer from 0 to 100" in error for error in report.errors))

    def test_real_problem_solver_example_pack_is_usable(self):
        source_root = Path(__file__).resolve().parent.parent
        example_pack = source_root / "examples" / "creator_packs" / "real_problem_solver"
        report = run_doctor(example_pack)
        self.assertTrue(report.ok)

    def test_import_pack_copies_usable_example_pack(self):
        source_root = Path(__file__).resolve().parent.parent
        example_pack = source_root / "examples" / "creator_packs" / "real_problem_solver"
        target = self.project_root / "imported"

        report = import_pack(example_pack, target)

        self.assertTrue(report.success)
        self.assertTrue((target / "ocf.toml").exists())
        self.assertTrue(run_doctor(target).ok)

    def test_import_pack_rejects_arbitrary_directory(self):
        source = self.project_root / "not_a_pack"
        source.mkdir(parents=True)
        target = self.project_root / "imported"

        report = import_pack(source, target)

        self.assertFalse(report.success)
        self.assertTrue(any("ocf.toml" in error for error in report.errors))

    def test_export_pack_copies_customizable_layer(self):
        init_project(self.project_root)
        target = self.project_root.parent / "exported_pack"

        report = export_pack(self.project_root, target, include_content=True)

        self.assertTrue(report.success)
        self.assertTrue((target / "ocf.toml").exists())
        self.assertTrue((target / "workflows" / "generic_longform" / "workflow.json").exists())
        self.assertTrue((target / "content" / "first_item.md").exists())

    def test_export_pack_rejects_target_inside_project(self):
        init_project(self.project_root)
        target = self.project_root / "exports" / "pack"

        report = export_pack(self.project_root, target)

        self.assertFalse(report.success)
        self.assertTrue(any("outside the project root" in error for error in report.errors))

    def test_run_demo_creates_project_and_runs_first_stage(self):
        source_root = Path(__file__).resolve().parent.parent
        target = self.project_root / "demo"

        report = run_demo(source_root, target_dir=str(target), force=True)

        self.assertTrue(report.success)
        self.assertTrue((target / "content" / "real_problem_experiment.md").exists())
        self.assertTrue((target / "runs").exists())
        self.assertIn("validation", (target / "content" / "real_problem_experiment.md").read_text(encoding="utf-8"))

    def test_project_status_details_includes_next_action(self):
        init_project(self.project_root)

        report = project_status(self.project_root, detailed=True)

        self.assertTrue(report.success)
        self.assertTrue(any("next_action" in note for note in report.notes))

    def test_provider_guide_returns_known_provider_guidance(self):
        report = build_provider_guide("youtube")

        self.assertTrue(report.success)
        rendered = "\n".join(report.render_lines())
        self.assertIn("OCF_YOUTUBE_API_KEY", rendered)

    def test_provider_guide_rejects_unknown_provider(self):
        report = build_provider_guide("unknown")

        self.assertFalse(report.success)
        self.assertTrue(report.errors)


if __name__ == "__main__":
    unittest.main()
