"""Structured evidence storage for provider-backed research."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from .contracts import EvidenceReference, normalize_key
from .providers.base import ProviderCallResult


@dataclass
class EvidenceStore:
    """Persist provider results under `evidence/` for later reuse."""

    project_root: Path

    @classmethod
    def from_project_root(cls, root) -> "EvidenceStore":
        return cls(project_root=Path(root).resolve())

    def record_result(
        self,
        item_id: str,
        stage_name: str,
        worker_role: str,
        result: ProviderCallResult,
    ) -> EvidenceReference:
        directory = self.project_root / "evidence" / normalize_key(item_id) / normalize_key(stage_name)
        directory.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S%f")
        slug = "{0}_{1}_{2}.json".format(
            timestamp,
            normalize_key(result.provider),
            normalize_key(result.capability),
        )
        path = directory / slug
        payload = {
            "item_id": normalize_key(item_id),
            "stage": normalize_key(stage_name),
            "worker_role": worker_role,
            "provider": result.provider,
            "capability": result.capability,
            "status": "ok" if result.ok else "error",
            "fetched_at": result.fetched_at,
            "input": result.input_payload,
            "output": result.output_payload,
            "source_urls": list(result.source_urls),
            "error_code": result.error_code,
            "error_message": result.error_message,
        }
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return EvidenceReference(
            provider=result.provider,
            capability=result.capability,
            status=payload["status"],
            path=path.resolve(),
            fetched_at=str(result.fetched_at),
            summary=self._summarize_payload(payload),
            source_urls=tuple(result.source_urls),
        )

    def list_stage_references(
        self,
        item_id: str,
        stage_name: str,
        limit: int = 5,
    ) -> Sequence[EvidenceReference]:
        directory = self.project_root / "evidence" / normalize_key(item_id) / normalize_key(stage_name)
        if not directory.exists():
            return tuple()
        references = []
        for path in sorted(directory.glob("*.json"), reverse=True)[:limit]:
            payload = json.loads(path.read_text(encoding="utf-8"))
            references.append(
                EvidenceReference(
                    provider=str(payload.get("provider", "")),
                    capability=str(payload.get("capability", "")),
                    status=str(payload.get("status", "")),
                    path=path.resolve(),
                    fetched_at=str(payload.get("fetched_at", "")),
                    summary=self._summarize_payload(payload),
                    source_urls=tuple(str(value) for value in payload.get("source_urls", [])),
                )
            )
        return tuple(references)

    def _summarize_payload(self, payload) -> str:
        if payload.get("status") != "ok":
            return str(payload.get("error_message", "provider call failed")).strip()
        output = payload.get("output", {})
        if isinstance(output, dict):
            return "stored evidence keys: {0}".format(", ".join(sorted(output.keys())[:5])) or "stored evidence"
        return "stored evidence"
