from sqlalchemy import select

from app.database import Model
from app.ingestion.huggingface import Snapshot, ingest


def test_import_update_and_replay(db):
    data = {
        "id": "org/model",
        "pipeline_tag": "image-to-text",
        "tags": ["license:mit"],
        "gated": "auto",
    }
    snapshot: Snapshot = {"metadata": data, "retrieved_at": "2025-01-01T00:00:00Z"}
    model = ingest(db, snapshot)
    assert model.license == "mit"
    assert model.access == "gated"
    assert {c.modality for c in model.channels} == {"image", "text"}
    newer: Snapshot = {
        "metadata": {**data, "pipeline_tag": "text-generation"},
        "retrieved_at": "2026-01-01T00:00:00Z",
    }
    ingest(db, newer)
    ingest(db, snapshot)
    db.expire_all()
    assert db.scalars(select(Model)).one().tasks[0].name == "text-generation"
    assert {c.modality for c in model.channels} == {"text"}
