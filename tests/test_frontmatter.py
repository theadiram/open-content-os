"""Tests for markdown parsing helpers."""

import unittest

from content_agent_framework.frontmatter import (
    parse_markdown_document,
    parse_scalar,
    parse_sections,
    render_markdown_document,
)


class FrontmatterParsingTest(unittest.TestCase):
    def test_parse_scalar(self):
        self.assertEqual(parse_scalar("true"), True)
        self.assertEqual(parse_scalar("42"), 42)
        self.assertEqual(parse_scalar("[a, b, c]"), ["a", "b", "c"])
        self.assertEqual(parse_scalar('"hello"'), "hello")

    def test_parse_markdown_document(self):
        text = "---\nid: demo\nhuman_review_required: false\n---\n# Raw Idea\nHello\n"
        metadata, body = parse_markdown_document(text)
        self.assertEqual(metadata["id"], "demo")
        self.assertEqual(metadata["human_review_required"], False)
        self.assertIn("# Raw Idea", body)

    def test_parse_sections(self):
        body = "# One\nFirst\n## Two\nSecond\n"
        sections = parse_sections(body)
        self.assertEqual(sections["One"], "First")
        self.assertEqual(sections["Two"], "Second")

    def test_parse_sections_ignores_headings_inside_code_fences(self):
        body = "# One\nBefore\n```md\n# Not A Section\n```\nAfter\n# Two\nSecond\n"
        sections = parse_sections(body)
        self.assertEqual(sorted(sections.keys()), ["One", "Two"])
        self.assertIn("# Not A Section", sections["One"])
        self.assertEqual(sections["Two"], "Second")

    def test_render_markdown_document_round_trip(self):
        metadata = {"id": "demo", "human_review_required": False}
        sections = {"Raw Idea": "Hello", "Run Log": "- created"}
        rendered = render_markdown_document(metadata, sections)
        parsed_metadata, body = parse_markdown_document(rendered)
        parsed_sections = parse_sections(body)
        self.assertEqual(parsed_metadata["id"], "demo")
        self.assertEqual(parsed_sections["Raw Idea"], "Hello")
        self.assertEqual(parsed_sections["Run Log"], "- created")


if __name__ == "__main__":
    unittest.main()
