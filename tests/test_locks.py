"""Tests for lock enforcement and lock state."""

import shutil
import tempfile
import unittest
from pathlib import Path

from content_agent_framework.execution import StageExecutor
from content_agent_framework.locks import LockController
from content_agent_framework.project import load_content_item
from content_agent_framework.review import ReviewController


class LockControllerTest(unittest.TestCase):
    def setUp(self):
        self.source_root = Path(__file__).resolve().parent.parent
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_root = Path(self.temp_dir.name) / "open_content_framework"
        shutil.copytree(self.source_root, self.project_root)
        self.item_path = self.project_root / "content" / "demo_longform_item.md"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_approve_package_review_creates_locks(self):
        self._write_item(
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

# Raw Idea

Idea.

# Title Thumbnail Directions

Direction set ready for review.

# Run Log

- scaffold item created
"""
        )
        controller = ReviewController.from_project_root(self.project_root)
        controller.approve(
            self.item_path,
            note="approved packaging",
            payload={"top_choices": ["pair_1", "pair_2", "pair_3"], "primary_choice": "pair_2"},
        )

        snapshot = LockController.from_project_root(self.project_root).list_locks(self.item_path)
        self.assertIn("Title Thumbnail Directions", snapshot.locked_sections)
        self.assertIn("Packaging Selection", snapshot.locked_sections)

    def test_execution_fails_on_locked_write_without_autonomous_mode(self):
        self._write_item(
            """
---
id: demo_longform_item
title: A Demo Long-Form Content Item
workflow: generic_longform
creator_profile: generic_builder
current_stage: ideation
status: active
human_review_required: false
priority: high
locked_sections: [Research]
---

# Raw Idea

Idea.

# Research

Locked research section.

# Run Log

- scaffold item created
"""
        )
        executor = StageExecutor.from_project_root(self.project_root)
        outcome = executor.execute_item(self.item_path)

        self.assertFalse(outcome.success)
        self.assertEqual(outcome.status, "blocked")
        self.assertTrue(any("locked write conflict" in blocker for blocker in outcome.blockers))

    def test_autonomous_mode_can_bypass_locked_write(self):
        self._write_item(
            """
---
id: demo_longform_item
title: A Demo Long-Form Content Item
workflow: generic_longform
creator_profile: generic_builder
current_stage: ideation
status: active
human_review_required: false
priority: high
autonomous_mode: true
locked_sections: [Research]
---

# Raw Idea

Idea.

# Research

Locked research section.

# Run Log

- scaffold item created
"""
        )
        executor = StageExecutor.from_project_root(self.project_root)
        outcome = executor.execute_item(self.item_path)

        self.assertTrue(outcome.success)
        updated = load_content_item(self.item_path)
        self.assertEqual(updated.current_stage, "validation")

    def _write_item(self, text: str) -> None:
        self.item_path.write_text(text.lstrip(), encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
