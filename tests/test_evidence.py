import json
from pathlib import Path

from sqlalchemy import select

from app.database import DatasetUse, Evaluation
from app.ingestion.evidence import SUPPLEMENT, clean_snapshot
from app.ingestion.huggingface import Snapshot, ingest
from app.ingestion.normalization import Metadata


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


def test_refresh_is_atomic_and_replaces_evidence(db):
    raw = {
        "id": "org/model",
        "cardData": {"datasets": ["mentioned"]},
        "model-index": [
            {
                "results": [
                    {
                        "task": {"type": "qa"},
                        "dataset": {"type": "exam", "split": "test"},
                        "metrics": [
                            {"type": "accuracy", "value": 0.9, "verifyToken": "sensitive"},
                            {"type": "bad", "value": float("nan")},
                        ],
                    }
                ]
            }
        ],
    }
    metadata = clean_snapshot(raw)
    assert "sensitive" not in str(metadata)
    old: Snapshot = {"metadata": metadata, "retrieved_at": "2026-01-01T00:00:00Z"}
    ingest(db, old)
    ingest(db, old)
    assert db.scalars(select(Evaluation)).one().scores == {"accuracy": 0.9}
    assert set(db.scalars(select(DatasetUse.role))) == {"Card reference", "Evaluation"}
    ingest(db, {"metadata": {"id": "org/model"}, "retrieved_at": "2026-01-02T00:00:00Z"})
    ingest(db, old)
    assert db.scalar(select(Evaluation)) is None
    assert db.scalar(select(DatasetUse)) is None
