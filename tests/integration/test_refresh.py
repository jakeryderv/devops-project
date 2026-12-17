from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app.catalog import register
from app.database import Base, Model, Source, get_engine
from app.ingestion import huggingface as hub
from app.schemas import Entry


@pytest.fixture
def isolated(monkeypatch):
    # These tests commit across multiple connections. Contain all writes in a new schema.
    name = f"test_{uuid4().hex}"
    engine = get_engine().execution_options(schema_translate_map={None: name})
    with engine.begin() as conn:
        conn.execute(CreateSchema(name))
        Base.metadata.create_all(conn)
    monkeypatch.setattr(hub, "get_engine", lambda: engine)
    try:
        yield engine
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(name, cascade=True))


def test_refresh_retains_successes(isolated, monkeypatch, capsys):
    attempted = []

    def fetch(identifier):
        attempted.append(identifier)
        if len(attempted) == 2:
            raise httpx.ReadTimeout("unavailable")
        return {"metadata": {"id": identifier}, "retrieved_at": "2026-01-01T00:00:00Z"}

    monkeypatch.setattr(hub, "fetch", fetch)
    monkeypatch.setattr("sys.argv", ["import", "--refresh", "--limit", "3"])
    with pytest.raises(SystemExit) as error:
        hub.main()
    assert error.value.code == 1
    assert "Refreshed 2 of 3" in capsys.readouterr().out
    with Session(isolated) as db:
        assert set(db.scalars(select(Source.external_id))) == {attempted[0], attempted[2]}


def test_concurrent_registration(isolated):
    barrier = Barrier(2)

    def add(_):
        with Session(isolated) as db:
            barrier.wait(timeout=5)
            try:
                register(db, Entry(name="Same", organization="Lab"))
            except HTTPException as exc:
                return exc.status_code
            return 201

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(add, range(2))) == [201, 409]


def test_concurrent_import_preserves_newest(isolated):
    barrier = Barrier(2)

    def import_revision(day):
        with Session(isolated) as db, db.begin():
            barrier.wait(timeout=5)
            hub.ingest(
                db,
                {
                    "metadata": {"id": "lab/model", "sha": str(day)},
                    "retrieved_at": f"2026-01-0{day}T00:00:00Z",
                },
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(import_revision, [1, 2]))
    with Session(isolated) as db:
        assert db.scalars(select(Source)).one().metadata_snapshot["sha"] == "2"
        assert db.scalars(select(Model)).one().name == "model"
