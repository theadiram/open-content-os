"""Tests for provider/tooling infrastructure."""

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from content_agent_framework.evidence import EvidenceStore
from content_agent_framework.execution import StageExecutor
from content_agent_framework.providers.youtube import YouTubeProviderClient
from content_agent_framework.project import FrameworkProject, load_content_item
from content_agent_framework.tooling import ProviderRegistry


class ToolingInfrastructureTest(unittest.TestCase):
    def setUp(self):
        self.source_root = Path(__file__).resolve().parent.parent
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_root = Path(self.temp_dir.name) / "open_content_framework"
        shutil.copytree(self.source_root, self.project_root)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_provider_registry_lists_stubbed_capabilities(self):
        registry = ProviderRegistry.build_default(env={})
        statuses = {status.provider: status for status in registry.list_providers()}
        capabilities = {capability.name: capability for capability in registry.list_capabilities()}

        self.assertIn("youtube", statuses)
        self.assertFalse(statuses["youtube"].configured)
        self.assertIn("OCF_YOUTUBE_API_KEY", statuses["youtube"].missing_env_vars)
        self.assertIn("youtube.search_videos", capabilities)
        self.assertFalse(capabilities["youtube.search_videos"].configured)

    def test_toolbox_invocation_records_evidence(self):
        registry = ProviderRegistry.build_default(env={})
        evidence_store = EvidenceStore.from_project_root(self.project_root)
        toolbox = registry.build_toolbox(
            evidence_store=evidence_store,
            item_id="demo_longform_item",
            stage_name="ideation",
            worker_role="research_ideation_agent",
            allowed_capabilities=("youtube.search_videos",),
        )

        result = toolbox.invoke("youtube.search_videos", {"query": "india ai problem solving"})
        evidence_refs = evidence_store.list_stage_references("demo_longform_item", "ideation")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "missing_config")
        self.assertTrue(result.evidence_path)
        self.assertTrue(evidence_refs)
        self.assertEqual(evidence_refs[0].capability, "youtube.search_videos")

    def test_execution_scaffold_surfaces_allowed_capabilities(self):
        executor = StageExecutor.from_project_root(self.project_root)
        item_path = self.project_root / "content" / "demo_longform_item.md"

        outcome = executor.execute_item(item_path)
        updated_item = load_content_item(item_path)
        project = FrameworkProject.load(self.project_root)
        workflow = project.require_workflow("generic_longform")

        self.assertTrue(outcome.success)
        self.assertIn("**Allowed Capabilities**", updated_item.sections["Research"])
        self.assertIn("youtube.search_videos", updated_item.sections["Research"])
        self.assertIn("**Candidate Idea Set**", updated_item.sections["Idea Generation"])
        self.assertIn("proof_first_experiment", updated_item.sections["Idea Generation"])
        self.assertIn("youtube.search_videos", workflow.require_stage("ideation").allowed_capabilities)

    def test_youtube_data_api_v3_adapter_normalizes_search_results(self):
        client = YouTubeProviderClient(
            env={
                "OCF_YOUTUBE_PROVIDER": "youtube_data_api_v3",
                "OCF_YOUTUBE_API_KEY": "test-key",
            }
        )
        search_response = {
            "pageInfo": {"totalResults": 1},
            "items": [
                {
                    "id": {"videoId": "abc123"},
                    "snippet": {
                        "title": "How I built this",
                        "description": "A build story",
                        "publishedAt": "2026-04-01T00:00:00Z",
                        "channelId": "chan1",
                        "channelTitle": "Builder Lab",
                        "thumbnails": {"high": {"url": "https://img.youtube.com/abc123/hqdefault.jpg"}},
                    },
                }
            ],
        }
        videos_response = {
            "items": [
                {
                    "id": "abc123",
                    "snippet": {
                        "title": "How I built this",
                        "description": "A build story",
                        "publishedAt": "2026-04-01T00:00:00Z",
                        "channelId": "chan1",
                        "channelTitle": "Builder Lab",
                        "thumbnails": {"high": {"url": "https://img.youtube.com/abc123/hqdefault.jpg"}},
                    },
                    "statistics": {
                        "viewCount": "12345",
                        "likeCount": "678",
                        "commentCount": "90",
                    },
                    "contentDetails": {"duration": "PT12M34S"},
                }
            ]
        }

        with patch.object(
            client,
            "_request_json",
            side_effect=[search_response, videos_response],
        ):
            result = client.call("youtube.search_videos", {"query": "india ai builder", "max_results": 1})

        self.assertTrue(result.ok)
        self.assertEqual(result.capability, "youtube.search_videos")
        self.assertEqual(result.output_payload["query"], "india ai builder")
        self.assertEqual(len(result.output_payload["items"]), 1)
        video = result.output_payload["items"][0]
        self.assertEqual(video["video_id"], "abc123")
        self.assertEqual(video["view_count"], 12345)
        self.assertEqual(video["duration"], "PT12M34S")
        self.assertEqual(video["url"], "https://www.youtube.com/watch?v=abc123")


if __name__ == "__main__":
    unittest.main()
