from sqlalchemy import select

from app.database import DatasetUse, Evaluation
from app.ingestion.evidence import clean_snapshot
from app.ingestion.huggingface import Snapshot, ingest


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
