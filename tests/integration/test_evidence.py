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


def test_qwen_comparison_separates_thinking_modes(client, db):
    import json
    from pathlib import Path

    from app.research import charts

    names = {"Qwen/Qwen3-0.6B", "Qwen/Qwen3-8B", "Qwen/Qwen3-14B"}
    rows = json.loads(Path("data/seed/models.json").read_text())
    ids = [ingest(db, row).id for row in rows if row["metadata"]["id"] in names]
    models = [client.get(f"/api/models/{i}").json() for i in ids]
    assert len(models) == 3
    charts_by_mode = {(c["dataset"], c["protocol"]["config"]): c for c in charts(models)}
    assert len(charts_by_mode) == 6
    for chart in charts_by_mode.values():
        assert len(chart["points"]) == 3
        assert all(
            p["url"].startswith("https://arxiv.org/pdf/2505.09388v1#page=") for p in chart["points"]
        )
    for mode, expected in [("Thinking", [70.4, 67.3, 15.1]), ("Non-thinking", [23.3, 20.9, 2.6])]:
        assert [p["value"] for p in charts_by_mode["AIME 2025", mode]["points"]] == expected
    page = client.get("/benchmarks", params={"name": "AIME 2025"})
    assert page.status_code == 200
    assert "Non-thinking" in page.text
    assert "Thinking" in page.text
