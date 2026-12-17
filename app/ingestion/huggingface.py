"""Load offline snapshots or refresh named models from the public registry."""

import argparse
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import TypedDict

import httpx
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.catalog import save
from app.database import Model, Source, get_engine
from app.ingestion.evidence import clean_snapshot, notes, record
from app.ingestion.normalization import Metadata


class Snapshot(TypedDict):
    metadata: dict
    retrieved_at: str


def fetch(identifier: str) -> Snapshot:
    if not re.fullmatch(r"[\w-][\w.-]*/[\w-][\w.-]*", identifier):
        raise ValueError("Expected organization/model")
    for attempt in range(3):
        try:
            response = httpx.get(
                f"https://huggingface.co/api/models/{identifier}", timeout=12, follow_redirects=True
            )
            if response.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
                break
        except httpx.TransportError:
            if attempt == 2:
                raise
        time.sleep(2**attempt)
    raw = clean_snapshot(response.raise_for_status().json())
    if raw["id"] != identifier:
        raise ValueError("Registry returned a different identifier")
    return {"metadata": raw, "retrieved_at": datetime.now(UTC).isoformat()}


def ingest(db: Session, snapshot: Snapshot) -> Model:
    raw = snapshot["metadata"]
    meta = Metadata.model_validate(raw)
    when = datetime.fromisoformat(snapshot["retrieved_at"])
    if when.tzinfo is None:
        raise ValueError("A retrieval timezone is required")
    # A row lock alone cannot protect the first import when no model exists yet.
    # Serialize this registry ID until commit, then check the latest timestamp.
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(meta.id, 0))))
    model = db.scalar(select(Model).join(Source).where(Source.external_id == meta.id))
    if model and model.source and model.source.retrieved_at >= when:
        return model
    entry = meta.normalize()
    extra = notes(meta)
    entry.description = extra.get("description", "")
    entry.family = extra.get("family")
    entry.specs.update(extra.get("specs", {}))
    model = save(db, entry, model)
    if not model.source:
        model.source = Source(external_id=meta.id, url=f"https://huggingface.co/{meta.id}")
    assert model.source is not None
    model.source.metadata_snapshot = raw
    model.source.retrieved_at = when
    record(db, model, meta, raw)
    db.flush()
    return model


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "ids", nargs="*", help="organization/model identifiers (omit for offline seed)"
    )
    parser.add_argument(
        "--refresh", action="store_true", help="Refresh one rotating batch of the curated list"
    )
    parser.add_argument("--limit", type=int, default=30)
    args = parser.parse_args()
    if args.refresh:
        if args.ids or not 1 <= args.limit <= 100:
            parser.error("Refresh takes no IDs and requires 1 to 100 records")
        seed = json.loads(Path("data/seed/models.json").read_text())
        start = (datetime.now(UTC).date().toordinal() * args.limit) % len(seed)
        failed = []
        for i in range(args.limit):
            identifier = seed[(start + i) % len(seed)]["metadata"]["id"]
            try:
                snapshot = fetch(identifier)
                with Session(get_engine()) as db, db.begin():
                    ingest(db, snapshot)
            except (
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
                httpx.HTTPError,
                IntegrityError,
            ) as exc:
                print(f"{identifier}: {type(exc).__name__}")
                failed.append(identifier)
        print(f"Refreshed {args.limit - len(failed)} of {args.limit} models")
        if failed:
            raise SystemExit(1)
        return
    snapshots = (
        [fetch(i) for i in args.ids]
        if args.ids
        else json.loads(Path("data/seed/models.json").read_text())
    )
    with Session(get_engine()) as db, db.begin():
        for snapshot in sorted(snapshots, key=lambda row: row["metadata"]["id"]):
            ingest(db, snapshot)
    print(f"Processed {len(snapshots)} registry records")


if __name__ == "__main__":
    main()
