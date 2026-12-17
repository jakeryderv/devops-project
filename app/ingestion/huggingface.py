"""Load offline snapshots or refresh named models from the public registry."""

import argparse
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import save
from app.database import Model, Source, engine
from app.ingestion.normalization import Metadata


def fetch(identifier: str):
    if not re.fullmatch(r"[\w-][\w.-]*/[\w-][\w.-]*", identifier):
        raise ValueError("Expected organization/model")
    response = httpx.get(
        f"https://huggingface.co/api/models/{identifier}", timeout=15, follow_redirects=True
    )
    return {
        "metadata": response.raise_for_status().json(),
        "retrieved_at": datetime.now(UTC).isoformat(),
    }


def ingest(db: Session, snapshot: dict):
    raw = snapshot["metadata"]
    meta = Metadata.model_validate(raw)
    when = datetime.fromisoformat(snapshot["retrieved_at"])
    if when.tzinfo is None:
        raise ValueError("A retrieval timezone is required")
    model = db.scalar(select(Model).join(Source).where(Source.external_id == meta.id))
    if model and model.source and model.source.retrieved_at >= when:
        return model
    entry = meta.normalize()
    model = save(db, entry, model)
    if not model.source:
        model.source = Source(external_id=meta.id, url=f"https://huggingface.co/{meta.id}")
    assert model.source is not None
    model.source.metadata_snapshot = raw
    model.source.retrieved_at = when
    db.flush()
    return model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "ids", nargs="*", help="organization/model identifiers (omit for offline seed)"
    )
    args = parser.parse_args()
    snapshots = (
        [fetch(i) for i in args.ids]
        if args.ids
        else json.loads(Path("data/seed/models.json").read_text())
    )
    with Session(engine) as db, db.begin():
        for snapshot in snapshots:
            ingest(db, snapshot)
    print(f"Processed {len(snapshots)} registry records")


if __name__ == "__main__":
    main()
