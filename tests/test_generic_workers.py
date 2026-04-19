"""Tests for the generic downstream worker baselines."""

import shutil
import tempfile
import unittest
from pathlib import Path

from content_agent_framework.execution import StageExecutor
from content_agent_framework.frontmatter import render_markdown_document
from content_agent_framework.project import load_content_item


class GenericWorkerBaselineTest(unittest.TestCase):
    def setUp(self):
        self.source_root = Path(__file__).resolve().parent.parent
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_root = Path(self.temp_dir.name) / "open_content_framework"
        shutil.copytree(self.source_root, self.project_root)
        self.item_path = self.project_root / "content" / "demo_longform_item.md"
        self.executor = StageExecutor.from_project_root(self.project_root)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_validation_and_packaging_workers_produce_real_baselines(self):
        self.executor.execute_item(self.item_path)  # ideation
        self.executor.execute_item(self.item_path)  # validation
        self.executor.execute_item(self.item_path)  # packaging

        item = load_content_item(self.item_path)
        self.assertIn("**Decision Summary**", item.sections["Validation"])
        self.assertIn("pass / hold / fail", item.sections["Validation"])
        self.assertIn("**Per-Dimension Score**", item.sections["Validation"])
        self.assertIn("chosen candidate", item.sections["Validation"])

        self.assertIn("**Ranked Title + Thumbnail Pairs**", item.sections["Title Thumbnail Directions"])
        self.assertIn("**Top 3 Recommended Pairs**", item.sections["Title Thumbnail Directions"])
        self.assertIn("designer-ready thumbnail brief", item.sections["Title Thumbnail Directions"].lower())

    def test_draft_and_final_production_workers_produce_real_baselines(self):
        self.executor.execute_item(self.item_path)  # ideation
        self.executor.execute_item(self.item_path)  # validation
        self.executor.execute_item(self.item_path)  # packaging

        self._rewrite_item(
            metadata_updates={
                "current_stage": "draft_direction",
                "status": "active",
                "human_review_required": False,
            }
        )
        self.executor.execute_item(self.item_path)

        draft_item = load_content_item(self.item_path)
        self.assertIn("**Video Thesis**", draft_item.sections["Draft Direction"])
        self.assertIn("**Recommended Hook**", draft_item.sections["Draft Direction"])
        self.assertIn("**Outline**", draft_item.sections["Draft Direction"])
        self.assertIn("**Retention Plan**", draft_item.sections["Draft Direction"])

        self._rewrite_item(
            metadata_updates={
                "current_stage": "final_production",
                "status": "active",
                "human_review_required": False,
            },
            section_updates={
                "Human Draft": (
                    "I started with one real systems problem and one honest question. "
                    "Could I make progress on it without pretending I had everything figured out?\n\n"
                    "The first thing I learned was that the obvious bottleneck was not the real one. "
                    "The real issue was hidden in how the process was set up.\n\n"
                    "So I built the smallest possible response, tested it, and used the result to figure out what actually mattered."
                )
            },
        )
        self.executor.execute_item(self.item_path)

        final_item = load_content_item(self.item_path)
        self.assertIn("**Polish Table**", final_item.sections["Final Production"])
        self.assertIn("**Do-Not-Change Lines**", final_item.sections["Final Production"])
        self.assertIn("**Production Script By Section**", final_item.sections["Final Production"])
        self.assertIn("**Metadata**", final_item.sections["Final Production"])

    def _rewrite_item(self, metadata_updates=None, section_updates=None) -> None:
        item = load_content_item(self.item_path)
        metadata = dict(item.metadata)
        sections = dict(item.sections)
        metadata.update(metadata_updates or {})
        sections.update(section_updates or {})
        self.item_path.write_text(render_markdown_document(metadata, sections), encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
