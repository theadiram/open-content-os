"""Tests for the generic workflow orchestrator scaffold."""

import shutil
import tempfile
import unittest
from pathlib import Path

from content_agent_framework.orchestrator import WorkflowOrchestrator
from content_agent_framework.project import FrameworkProject


class OrchestratorTest(unittest.TestCase):
    def setUp(self):
        self.source_root = Path(__file__).resolve().parent.parent
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_root = Path(self.temp_dir.name) / "open_content_framework"
        shutil.copytree(self.source_root, self.project_root)
        self.project = FrameworkProject.load(self.project_root)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_project_loads_workflow_and_profile(self):
        workflow_names = [workflow.name for workflow in self.project.list_workflows()]
        profile_ids = [profile.identifier for profile in self.project.list_creator_profiles()]
        skill_pack_names = [pack.name for pack in self.project.list_skill_packs()]
        self.assertIn("generic_longform", workflow_names)
        self.assertIn("generic_builder", profile_ids)
        self.assertIn("generic_longform", skill_pack_names)

    def test_plan_for_demo_item(self):
        orchestrator = WorkflowOrchestrator(project=self.project)
        plan = orchestrator.plan_for_item("content/demo_longform_item.md")
        self.assertEqual(plan.stage, "ideation")
        self.assertEqual(plan.agent_role, "research_ideation_agent")
        self.assertTrue(plan.is_ready)
        self.assertEqual(plan.next_stage, "validation")
        self.assertIn("brand_context", plan.required_skills)
        self.assertIn("research", plan.required_skills)
        self.assertIn("idea_generation", plan.required_skills)


if __name__ == "__main__":
    unittest.main()
