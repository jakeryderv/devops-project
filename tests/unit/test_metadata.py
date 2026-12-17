import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.ingestion.evidence import SUPPLEMENT
from app.ingestion.huggingface import fetch
from app.ingestion.normalization import Metadata


def test_missing_and_invalid_fields():
    entry = Metadata(id="org/unknown").normalize()
    assert entry.inputs == []
    assert entry.specs == {}
    assert entry.access == "unknown"
    with pytest.raises(ValidationError):
        Metadata.model_validate({"id": "bad"})
    with pytest.raises(ValueError, match="Expected organization/model"):
        fetch("../other")


def test_seed_has_unique_ids_and_matching_revisions():
    rows = json.loads(Path("data/seed/models.json").read_text())
    metadata = [Metadata.model_validate(r["metadata"]) for r in rows]
    revisions = {m.id: m.sha for m in metadata}
    assert len(revisions) == len(rows) == 300
    assert all(m.normalize().inputs and m.normalize().outputs for m in metadata)
    for name, info in SUPPLEMENT.items():
        assert revisions[name] == info["revision"]
        for result in info.get("results", []):
            assert result["url"].startswith("https://")
            assert all(type(x) in (int, float) for x in result["scores"].values())
