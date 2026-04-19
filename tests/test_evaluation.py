"""Tests for the deeper eval runtime."""

import shutil
import tempfile
import unittest
from pathlib import Path

from content_agent_framework.evaluation import EvaluationEngine
from content_agent_framework.execution import StageExecutor
from content_agent_framework.project import load_content_item, load_stage_eval_definition


class EvaluationEngineTest(unittest.TestCase):
    def setUp(self):
        self.source_root = Path(__file__).resolve().parent.parent
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_root = Path(self.temp_dir.name) / "open_content_framework"
        shutil.copytree(self.source_root, self.project_root)
        self.item_path = self.project_root / "content" / "demo_longform_item.md"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_execution_persists_eval_log_and_summary(self):
        executor = StageExecutor.from_project_root(self.project_root)

        outcome = executor.execute_item(self.item_path)

        self.assertTrue(outcome.success)
        self.assertTrue(outcome.eval_log_path.exists())
        self.assertIn(outcome.eval_verdict, {"pass", "warn"})

        updated = load_content_item(self.item_path)
        self.assertEqual(updated.metadata.get("last_eval_stage"), "ideation")
        self.assertIn("ideation", updated.sections["Eval Summary"])

    def test_eval_stage_runs_on_demand_for_human_writing(self):
        self.item_path.write_text(
            """
---
id: demo_longform_item
title: A Demo Long-Form Content Item
workflow: generic_longform
creator_profile: generic_builder
current_stage: human_writing
status: awaiting_human
human_review_required: true
priority: high
---

# Draft Direction

Structured writing direction.

# Human Draft

Hook.

Body.

Ending.
""".lstrip(),
            encoding="utf-8",
        )
        evaluator = EvaluationEngine.from_project_root(self.project_root)

        report = evaluator.evaluate_item_stage(self.item_path, stage_name="human_writing")

        self.assertEqual(report.stage, "human_writing")
        self.assertTrue(report.eval_log_path.exists())
        updated = load_content_item(self.item_path)
        self.assertEqual(updated.metadata.get("last_eval_stage"), "human_writing")
        self.assertIn("human_writing", updated.sections["Eval Summary"])

    def test_eval_loader_accepts_public_template_aliases(self):
        eval_path = self.project_root / "evals" / "generic_longform" / "alias_stage.json"
        eval_path.write_text(
            """
{
  "stage": "Alias Stage",
  "description": "Alias schema example.",
  "required_sections": ["Output"],
  "pass_threshold": 80,
  "low_quality_blocks": true,
  "rubric": [
    {
      "name": "clarity",
      "description": "Clear enough to use.",
      "weight": 100
    }
  ]
}
""".lstrip(),
            encoding="utf-8",
        )

        definition = load_stage_eval_definition(eval_path)

        self.assertEqual(definition.stage_name, "alias_stage")
        self.assertEqual(definition.artifact_sections, ("Output",))
        self.assertEqual(definition.rubric_threshold, 80)
        self.assertFalse(definition.allow_warn_below_threshold)
        self.assertEqual(definition.dimensions[0].guidance, "Clear enough to use.")


if __name__ == "__main__":
    unittest.main()
