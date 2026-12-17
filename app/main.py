from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.catalog import DB, Entry, Filters, describe, lookup, pair, register, search
from app.database import Model

app = FastAPI(title="Model Atlas")


@app.get("/healthz")
def health():
    return {"status": "alive"}


@app.get("/ready")
def ready(db: DB):
    try:
        db.execute(select(Model.id).limit(1))
    except SQLAlchemyError as error:
        raise HTTPException(503, "Catalog unavailable") from error
    return {"status": "ready"}


@app.get("/api/models")
def models(db: DB, filters: Annotated[Filters, Query()]):
    return search(db, filters)


@app.post("/api/models", status_code=201)
def create(db: DB, entry: Entry):
    return describe(register(db, entry))


@app.get("/api/models/{model_id}")
def detail(db: DB, model_id: int):
    return lookup(db, model_id)


@app.get("/api/compare")
def compare(db: DB, left: int, right: int):
    return pair(db, left, right)
