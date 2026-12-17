from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.catalog import DB, Entry, Filters, lookup, pair, register, search
from app.database import Model
from app.web import router

app = FastAPI(title="Model Atlas")
app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.include_router(router)


@app.get("/healthz")
def health() -> dict[str, str]:
    return {"status": "alive"}


@app.get("/ready")
def ready(db: DB) -> dict[str, str]:
    try:
        db.execute(select(Model.id).limit(1))
    except SQLAlchemyError as error:
        raise HTTPException(503, "Catalog unavailable") from error
    return {"status": "ready"}


@app.get("/api/models")
def models(db: DB, filters: Annotated[Filters, Query()]) -> list[dict]:
    return search(db, filters)


@app.post("/api/models", status_code=201)
def create(db: DB, entry: Entry) -> dict:
    return lookup(db, register(db, entry).id)


@app.get("/api/models/{model_id}")
def detail(db: DB, model_id: int) -> dict:
    return lookup(db, model_id)


@app.get("/api/compare")
def compare(db: DB, left: int, right: int) -> list[dict]:
    return pair(db, left, right)


@app.exception_handler(OperationalError)
def database_outage(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": "Catalog unavailable"},
        headers={"Retry-After": "3"},
    )
