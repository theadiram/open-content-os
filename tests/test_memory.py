"""Tests for the memory runtime."""

import shutil
import tempfile
import unittest
from pathlib import Path

from content_agent_framework.execution import StageExecutor
from content_agent_framework.memory import MemoryController
from content_agent_framework.review import ReviewController


class MemoryRuntimeTest(unittest.TestCase):
    def setUp(self):
        self.source_root = Path(__file__).resolve().parent.parent
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_root = Path(self.temp_dir.name) / "open_content_framework"
        shutil.copytree(self.source_root, self.project_root)
        self.item_path = self.project_root / "content" / "demo_longform_item.md"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_execution_creates_memory_candidates(self):
        executor = StageExecutor.from_project_root(self.project_root)
        controller = MemoryController.from_project_root(self.project_root)

        executor.execute_item(self.item_path)

        entries = controller.list_entries(status="candidate")
        memory_types = {entry.memory_type for entry in entries}
        self.assertIn("content_item_memory", memory_types)
        self.assertIn("workflow_memory", memory_types)
        self.assertIn("pattern_memory", memory_types)

    def test_repeated_eval_promotes_workflow_memory(self):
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

Direction.

# Human Draft

Hook.
""".lstrip(),
            encoding="utf-8",
        )
        controller = MemoryController.from_project_root(self.project_root)
        review_controller = ReviewController.from_project_root(self.project_root)

        review_controller.complete_human_stage(self.item_path, note="completed draft")
        # Rewind stage and run again to create the same lesson a second time.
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

Direction.

# Human Draft

Hook.
""".lstrip(),
            encoding="utf-8",
        )
        review_controller.complete_human_stage(self.item_path, note="completed draft again")

        promoted = controller.list_entries(memory_type="workflow_memory", status="promoted")
        self.assertTrue(promoted)
        self.assertGreaterEqual(promoted[0].occurrence_count, 2)

    def test_review_note_creates_creator_memory_candidate(self):
        self.item_path.write_text(
            """
---
id: demo_longform_item
title: A Demo Long-Form Content Item
workflow: generic_longform
creator_profile: generic_builder
current_stage: package_review
status: awaiting_human
human_review_required: true
priority: high
---

# Title Thumbnail Directions

Direction set ready for review.
""".lstrip(),
            encoding="utf-8",
        )
        controller = MemoryController.from_project_root(self.project_root)
        review_controller = ReviewController.from_project_root(self.project_root)

        review_controller.approve(
            self.item_path,
            note="I like sharper, more specific packaging decisions",
            payload={"top_choices": ["pair_1", "pair_2", "pair_3"], "primary_choice": "pair_2"},
        )

        creator_entries = controller.list_entries(memory_type="creator_memory", status="candidate")
        self.assertTrue(creator_entries)
        self.assertIn("sharper, more specific packaging decisions", creator_entries[0].lesson)


if __name__ == "__main__":
    unittest.main()
